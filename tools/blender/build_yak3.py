"""Build the Yakovlev Yak-3 exterior from the forensically vetted CC0 1.0 mgg8 GLB.

Adapts `/home/pavel/.cache/iron-skies/sketchfab-eastern-front-20261225/extracted/
yakovlev-yak-3/source/yakovlev-yak-3.glb` (mgg8 "airmuseums", CC0 1.0 Public Domain,
Sketchfab `d24c3e15b97945f2abb8781051e11a8f`, raw zip SHA-256 `7c52f558dee626fd`)
into the Iron Skies contract (+Y nose, +X starboard, +Z up, CoG at origin,
9.20 m span x 8.52 m length):
- Strips ALL 7 bundled mgg8 materials, 8 textures, UVs, floating 3D decals
  (stars / "18" / stripes), and source low-poly cockpit interior junk.
- Levels -9.96 deg from 3-point ground stance to flight datum and scales uniformly
  to exact 9.20 m span.
- Preserves signature Yak-3 flush wing-root oil-cooler intakes (no chin scoop),
  tucked ventral water radiator + articulated `RadiatorFlap`, sleek tapered cowling
  with 6x recessed VK-105PF2 exhaust stacks per side, pointed spinner + 3.00 m
  3-blade VISh-105SV propeller, static 20 mm ShVAK hub barrel + symmetric twin
  12.7 mm Berezin UBS upper-cowl gun troughs/barrels, and low-drag bubble canopy
  split cleanly into `Canopy`/`WindscreenFrame`, sliding `CanopyHood`
  (`CanopyHoodGlass`/`CanopyHoodFrame`), and `RearCanopyGlass`/`RearCanopyFrame`.
- Rebuilds exact straight-hinge `AileronL/R`, `FlapL/R`, `ElevatorL/R` via
  `hinged_surface.rebuild_trailing_surface` and forward-raked (-11.92 deg)
  `Rudder` via exact plane bisection with sealed coves (`Pivot = Vec3F.Zero`).
- Carves recessed main wheel wells in the lower inner wing and articulates
  symmetric `GearMainL/R`/`GearOleoL/R`/`GearWheelL/R`/`GearDoorsL/R` and
  `GearTail`/`GearWheelTail` with circular concentric tyres seated flush on
  `aircraft.json` gear contacts.
- Packs unified 4K `UVMap`, bakes world pos/nrm/tag + Cycles AO, synthesizes
  100% original Protected ADR-0015 late-1944 VVS AMT-11/AMT-12/AMT-7 PBR skin
  (`"27"`), and exports `game/assets/aircraft/yak3/model/yak3_lod0.glb`.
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
    repivot_and_parent,
    set_smooth_shading,
    set_tag_attribute,
)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SRC_GLB = os.path.expanduser(
    "~/.cache/iron-skies/sketchfab-eastern-front-20261225/extracted/yakovlev-yak-3/source/yakovlev-yak-3.glb"
)
OUT_GLB = os.path.join(ROOT, "game/assets/aircraft/yak3/model/yak3_lod0.glb")
OUT_BLEND = os.path.join(ROOT, "art/aircraft/yak3/yak3.blend")
TEX_DIR = os.path.join(ROOT, "game/assets/aircraft/yak3/model/textures")
CACHE_DIR = os.path.expanduser("~/.cache/iron-skies/agy-yak3/skin_bake")
SKIN_SCRIPT = os.path.join(ROOT, "tools/blender/build_yak3_skin.py")

# Exact Yak-3 datum transform from raw glTF-imported mgg8 mesh
LEVEL_PITCH_DEG = -9.96
SCALE_FACTOR = 9.20 / 9.1656  # 1.003753 -> exact 9.20 m published Yak-3 span
SHIFT_COG = Vector((0.0, -1.10, -1.00))

# Exact canopy seam Y stations in final Iron Skies Blender coordinates
CANOPY_WS_BOW_Y = -0.3763     # Front sliding hood bow (windscreen aft edge)
CANOPY_HOOD_AFT_Y = -1.0890   # Rear sliding hood bow (fixed rear canopy forward edge)
FUSE_CUT_FWD_Y = 0.060        # Ahead of windscreen foot (+0.0654)
FUSE_CUT_AFT_Y = -1.750       # Behind fixed rear canopy (-1.701)

# Exact forward-raked rudder sternpost (measured from raw mgg8 fin/rudder seam)
RUDDER_Z_BOT = 0.230
RUDDER_Z_TOP = 1.410
RUDDER_HINGE_Y_BOT = -4.624
RUDDER_RAKE_DEG = -11.92      # Negative = rakes forward (+Y) as +Z increases


def raw_to_final_y(y_raw: float) -> float:
    return y_raw * SCALE_FACTOR + SHIFT_COG.y


def raw_to_final_z(z_raw: float) -> float:
    return z_raw * SCALE_FACTOR + SHIFT_COG.z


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
    while len(obj.data.uv_layers) > 1:
        obj.data.uv_layers.remove(obj.data.uv_layers[-1])
    if not obj.data.uv_layers:
        obj.data.uv_layers.new(name="UVMap")
    else:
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


def weld_and_orient(
    o: bpy.types.Object,
    dist: float = 0.002,
    drop_internal_x_ribs: tuple[float, ...] = (),
) -> None:
    if o is None or o.type != "MESH" or len(o.data.polygons) == 0:
        return
    bm = bmesh.new()
    bm.from_mesh(o.data)
    if drop_internal_x_ribs:
        bm.normal_update()
        drop = [
            f for f in bm.faces
            if abs(f.normal.x) > 0.95
            and min(abs(abs(f.calc_center_median().x) - rx) for rx in drop_internal_x_ribs) < 0.03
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


def separate_welded_islands(
    src: bpy.types.Object,
    col: bpy.types.Collection,
    weld_dist: float = 0.0015,
    prefix: str = "Isl",
) -> list[bpy.types.Object]:
    """Weld *src* at *weld_dist* and return one new mesh object per connected face island."""
    bm = bmesh.new()
    bm.from_mesh(src.data)
    if weld_dist > 0.0:
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld_dist)
    orphan = [v for v in bm.verts if not v.link_faces]
    if orphan:
        bmesh.ops.delete(bm, geom=orphan, context="VERTS")
    bm.faces.ensure_lookup_table()

    seen: set[bmesh.types.BMFace] = set()
    objs: list[bpy.types.Object] = []
    idx = 0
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
        verts = []
        faces = []
        for fc in comp:
            fidx = []
            for v in fc.verts:
                vi = vmap.get(v.index)
                if vi is None:
                    vi = len(verts)
                    vmap[v.index] = vi
                    verts.append(tuple(v.co))
                fidx.append(vi)
            faces.append(tuple(fidx))
        me = bpy.data.meshes.new(f"{prefix}_{idx:03d}")
        me.from_pydata(verts, [], faces)
        me.update()
        obj = bpy.data.objects.new(f"{prefix}_{idx:03d}", me)
        col.objects.link(obj)
        set_smooth_shading(obj)
        objs.append(obj)
        idx += 1
    bm.free()
    return objs


def bisect_split(
    src: bpy.types.Object,
    name_pos: str,
    name_neg: str,
    plane_co: tuple[float, float, float],
    plane_no: tuple[float, float, float],
    col: bpy.types.Collection,
    keep_normals_from: bpy.types.Object | None = None,
) -> tuple[bpy.types.Object, bpy.types.Object]:
    """Exact geometric plane bisection splitting *src* into (+normal, -normal) halves."""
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


def mirror_object_x(src: bpy.types.Object, name: str, col: bpy.types.Collection) -> bpy.types.Object:
    """Create a clean X-mirrored copy with outward-recalculated normals."""
    dup = duplicate_mesh(src, name, col)
    bm = bmesh.new()
    bm.from_mesh(dup.data)
    for v in bm.verts:
        v.co.x = -v.co.x
    bmesh.ops.reverse_faces(bm, faces=bm.faces)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(dup.data)
    bm.free()
    dup.data.update()
    set_smooth_shading(dup)
    return dup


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


def rebuild_yak3_rudder(
    fin_static: bpy.types.Object,
    fin_envelope: bpy.types.Object,
    col: bpy.types.Collection,
    mat: bpy.types.Material,
    z_bot: float = RUDDER_Z_BOT,
    z_top: float = RUDDER_Z_TOP,
    hinge_y_bot: float = RUDDER_HINGE_Y_BOT,
    rake_deg: float = RUDDER_RAKE_DEG,
    gap: float = 0.006,
    n_span: int = 16,
    n_chord: int = 8,
) -> tuple[bpy.types.Object, bpy.types.Object, Vector, Vector]:
    """Rebuild the Yak-3 forward-raked (-11.92 deg) Rudder around a straight circular-nose sternpost."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = fin_envelope.evaluated_get(dg)
    me = ev.to_mesh()
    mw = fin_envelope.matrix_world
    verts_env = [mw @ v.co for v in me.vertices]
    polys_env = [list(p.vertices) for p in me.polygons]
    ev.to_mesh_clear()
    bvh = BVHTree.FromPolygons(verts_env, polys_env)

    def x_width(y: float, z: float) -> tuple[float, float] | None:
        hl = bvh.ray_cast(Vector((-1.2, y, z)), Vector((1.0, 0.0, 0.0)), 2.4)[0]
        hr = bvh.ray_cast(Vector((1.2, y, z)), Vector((-1.0, 0.0, 0.0)), 2.4)[0]
        if hl is None or hr is None or hr.x <= hl.x:
            return None
        return float(hl.x), float(hr.x)

    def trailing_y(z: float, y_start: float) -> float:
        # Scan back-to-front so any interior fin/rudder seam never stops the walk early.
        y = y_start - 1.20
        hit_y = None
        while y <= y_start:
            if x_width(y, z) is not None:
                hit_y = y
                break
            y += 0.005
        if hit_y is None:
            return y_start - 0.12
        lo, hi = hit_y - 0.005, hit_y
        for _ in range(10):
            mid = 0.5 * (lo + hi)
            if x_width(mid, z) is None:
                lo = mid
            else:
                hi = mid
        return hi

    tan_r = math.tan(math.radians(rake_deg))

    def axis_y(z: float) -> float:
        return hinge_y_bot - tan_r * (z - z_bot)

    z0 = z_bot + 0.008
    z1 = z_top - 0.014
    stations = [z0 + (z1 - z0) * i / (n_span - 1) for i in range(n_span)]

    def cosine_u(n: int) -> list[float]:
        return [0.5 * (1.0 - math.cos(math.pi * i / (n - 1))) for i in range(n)]

    # Pre-sample raw trailing-edge Y and fair into a smooth convex Yak-3 rudder profile
    # so any raw mesh trim-tab crease or polygon step never creates a notch.
    raw_te = []
    for z in stations:
        yc = axis_y(z)
        y_te = trailing_y(z, yc + 0.02)
        if y_te > yc - 0.08:
            y_te = yc - 0.08
        raw_te.append(y_te)

    # Upper convex hull of (z, -y_te) fills any inward bite/notch on the rudder trailing edge.
    pts_2d = [(stations[i], -raw_te[i]) for i in range(len(stations))]
    hull: list[tuple[float, float]] = []
    for pt in pts_2d:
        while len(hull) >= 2:
            x1, y1 = hull[-2]
            x2, y2 = hull[-1]
            x3, y3 = pt
            # Keep upper convex envelope (negative cross product means turning clockwise/convex up)
            if (x2 - x1) * (y3 - y1) - (y2 - y1) * (x3 - x1) >= 0.0:
                hull.pop()
            else:
                break
        hull.append(pt)

    faired_te = []
    hi_idx = 0
    for z in stations:
        while hi_idx + 1 < len(hull) and hull[hi_idx + 1][0] < z:
            hi_idx += 1
        if hi_idx + 1 < len(hull):
            z_a, v_a = hull[hi_idx]
            z_b, v_b = hull[hi_idx + 1]
            t = 0.0 if abs(z_b - z_a) < 1e-9 else (z - z_a) / (z_b - z_a)
            faired_te.append(-(v_a * (1.0 - t) + v_b * t))
        else:
            faired_te.append(-hull[-1][1])
    # One gentle interior binomial smoothing pass for a razor-clean aerodynamic trailing edge
    for _ in range(2):
        sm = faired_te[:]
        for i in range(1, len(sm) - 1):
            sm[i] = 0.25 * faired_te[i - 1] + 0.50 * faired_te[i] + 0.25 * faired_te[i + 1]
        faired_te = sm

    rings = []
    radii = []
    te_map = {}
    arc = [math.radians(a) for a in (90, 60, 30, 0, -30, -60, -90)]
    for z, y_te in zip(stations, faired_te):
        yc = axis_y(z)
        te_map[z] = y_te
        xw = x_width(yc, z) or (-0.018, 0.018)
        xc = 0.5 * (xw[0] + xw[1])
        r = max(0.010, 0.5 * (xw[1] - xw[0]) * 0.92)
        radii.append(r)

        port_pts, stbd_pts = [], []
        for u in cosine_u(n_chord)[:-1]:
            y = y_te + u * (yc - y_te)
            w = x_width(y, z)
            if w is None:
                hw = max(0.0025, r * (0.14 + 0.86 * u))
                xl, xr = xc - hw, xc + hw
            else:
                xl, xr = w
                if xr - xl < 0.004:
                    m = 0.5 * (xl + xr)
                    xl, xr = m - 0.002, m + 0.002
            stbd_pts.append((xr, y, z))
            port_pts.append((xl, y, z))
        nose = [(xc + r * math.sin(a), yc + r * math.cos(a), z) for a in arc]
        rings.append(stbd_pts + nose + list(reversed(port_pts)))

    z_cap = stations[-1] + 0.012
    yc_top = axis_y(stations[-1])
    y_te_top = te_map[stations[-1]]
    cap_ring = [
        (px * 0.35, 0.5 * (yc_top + y_te_top) + (py - 0.5 * (yc_top + y_te_top)) * 0.70, z_cap)
        for px, py, _ in rings[-1]
    ]
    rings.append(cap_ring)

    rudder_obj = loft("Rudder", rings, col, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)

    # Apply EdgeSplit modifier immediately so UV packing operates on final geometry
    bpy.ops.object.select_all(action="DESELECT")
    rudder_obj.select_set(True)
    bpy.context.view_layer.objects.active = rudder_obj
    for mod in list(rudder_obj.modifiers):
        bpy.ops.object.modifier_apply(modifier=mod.name)

    z_mid = 0.5 * (z_bot + z_top)
    pivot = Vector((0.0, axis_y(z_mid), z_mid))
    axis = Vector((0.0, -math.sin(math.radians(rake_deg)), math.cos(math.radians(rake_deg)))).normalized()
    for v in rudder_obj.data.vertices:
        v.co -= pivot
    rudder_obj.location = pivot
    rudder_obj.data.update()

    # Exact plane bisection of fin_static along y = axis_y(z) + gap
    plane_co = Vector((0.0, axis_y(z_mid) + gap, z_mid))
    plane_no = Vector((0.0, 1.0, tan_r)).normalized()
    bm = bmesh.new()
    bm.from_mesh(fin_static.data)
    mw_f = fin_static.matrix_world
    mwi_f = mw_f.inverted()
    bm.transform(mw_f)
    bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=plane_co, plane_no=plane_no)
    bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0.0, 0.0, z_bot), plane_no=(0.0, 0.0, 1.0))
    drop = [
        f for f in bm.faces
        if f.calc_center_median().z >= z_bot - 1e-4
        and (f.calc_center_median() - plane_co).dot(plane_no) < -1e-5
    ]
    if drop:
        bmesh.ops.delete(bm, geom=drop, context="FACES")
    orphan = [v for v in bm.verts if not v.link_faces]
    if orphan:
        bmesh.ops.delete(bm, geom=orphan, context="VERTS")
    bm.transform(mwi_f)
    bm.to_mesh(fin_static.data)
    bm.free()
    fin_static.data.update()

    # Sealed vertical fin sternpost cove
    max_r = max(radii)
    t_skin = 0.004
    cove_rings = []
    cove_zs = [z_bot + (z1 - z_bot) * i / (n_span - 1) for i in range(n_span)]
    for z in cove_zs:
        yc_ = axis_y(z) + gap
        ys_ = axis_y(z) + max_r + gap
        wc = x_width(yc_, z) or (-0.018, 0.018)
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
    return rudder_obj, cove_obj, axis, pivot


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
        for dy_probe in (0.0, 0.025, 0.06):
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


def carve_yak3_wheel_wells(
    wing_obj: bpy.types.Object,
    mats: dict[str, bpy.types.Material],
    col: bpy.types.Collection,
) -> list[bpy.types.Object]:
    """Carve recessed VVS A-14 grey-steel main wheel bays & leg troughs into lower inner wing."""
    bvh = make_bvh([wing_obj])
    well_parts: list[bpy.types.Object] = []
    # Yak-3 main wheels retract INWARD into center-wing circular bays centered at |x|=0.72, y=0.58
    wy_c = 0.585
    wx_bay = 0.720
    rad_cut = 0.275

    def _wing_z(x: float, y: float) -> tuple[float, float]:
        h_lo = bvh.ray_cast(Vector((x, y, -2.0)), Vector((0.0, 0.0, 1.0)), 4.0)[0]
        h_hi = bvh.ray_cast(Vector((x, y, 2.0)), Vector((0.0, 0.0, -1.0)), 4.0)[0]
        return (h_lo.z if h_lo else -0.49, h_hi.z if h_hi else -0.17)

    def _in_well(x: float, y: float, pad: float = 0.0) -> bool:
        ax = abs(x)
        if math.hypot(ax - wx_bay, y - wy_c) < (rad_cut + pad):
            return True
        if (wx_bay + 0.14 - pad) < ax < (1.36 + pad) and abs(y - wy_c) < (0.085 + pad):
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
        if _in_well(ctr.x, ctr.y, pad=0.10):
            for e in f.edges:
                sub_edges.add(e)
    if sub_edges:
        bmesh.ops.subdivide_edges(bm, edges=list(sub_edges), cuts=2, use_grid_fill=True)
        bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.faces.ensure_lookup_table()
    del_faces = [
        f for f in bm.faces
        if f.normal.z < -0.35 and _in_well(f.calc_center_median().x, f.calc_center_median().y, pad=-0.010)
    ]
    if del_faces:
        bmesh.ops.delete(bm, geom=del_faces, context="FACES")
    orphan = [v for v in bm.verts if not v.link_faces]
    if orphan:
        bmesh.ops.delete(bm, geom=orphan, context="VERTS")
    bm.to_mesh(wing_obj.data)
    bm.free()
    wing_obj.data.update()

    for sign, sfx in ((-1.0, "L"), (1.0, "R")):
        cx, cy, rad = sign * wx_bay, wy_c, rad_cut
        zlo_c, zhi_c = _wing_z(cx, cy)
        bay_roof_z = min(zhi_c - 0.045, zlo_c + 0.14)
        n_seg = 24
        liner_verts, liner_faces, roof_verts = [], [], []
        for i in range(n_seg):
            ang = math.tau * i / n_seg
            px = cx + rad * math.cos(ang)
            py = cy + rad * math.sin(ang)
            zlo, zhi = _wing_z(px, py)
            z_bot = zlo - 0.002
            z_top = min(zhi - 0.045, max(z_bot + 0.04, zlo + 0.14))
            liner_verts.append((px, py, z_bot))
            liner_verts.append((px, py, z_top))
            roof_verts.append((px, py, z_top))
        for i in range(n_seg):
            ni = (i + 1) % n_seg
            ang_mid = math.tau * (i + 0.5) / n_seg
            px_m = cx + rad * math.cos(ang_mid)
            py_m = cy + rad * math.sin(ang_mid)
            in_gap = (
                (sign > 0 and px_m > cx + 0.12 and abs(py_m - wy_c) < 0.09)
                or (sign < 0 and px_m < cx - 0.12 and abs(py_m - wy_c) < 0.09)
            )
            if not in_gap:
                a0, a1, b0, b1 = 2 * i, 2 * i + 1, 2 * ni, 2 * ni + 1
                liner_faces.append((a0, a1, b1, b0))
        r_start = len(liner_verts)
        liner_verts.append((cx, cy, bay_roof_z + 0.006))
        liner_verts.extend(roof_verts)
        for i in range(n_seg):
            ni = (i + 1) % n_seg
            liner_faces.append((r_start, r_start + 1 + ni, r_start + 1 + i))
        well_parts.append(mesh_object(f"WheelWellLiner_{sfx}", liner_verts, liner_faces, col, mats["wheel_well"], smooth=True))

        # Leg trough extending outboard to strut hinge |x|=1.36
        corners = [(sign * 0.86, wy_c - 0.085), (sign * 1.36, wy_c - 0.085), (sign * 1.36, wy_c + 0.085), (sign * 0.86, wy_c + 0.085)]
        if sign < 0:
            corners = list(reversed(corners))
        tb_v, tt_v = [], []
        for px, py in corners:
            zlo, zhi = _wing_z(px, py)
            tb_v.append((px, py, zlo - 0.002))
            tt_v.append((px, py, min(zhi - 0.045, max(zlo + 0.035, zlo + 0.12))))
        t_verts = tb_v + tt_v
        t_faces = [(7, 6, 5, 4), (0, 4, 5, 1), (2, 6, 7, 3)]
        t_faces.append((1, 5, 6, 2) if sign > 0 else (3, 7, 4, 0))
        well_parts.append(mesh_object(f"WheelWellTrough_{sfx}", t_verts, t_faces, col, mats["wheel_well"], smooth=False))
    return well_parts


def build_exterior_cockpit_legacy(
    mats: dict[str, bpy.types.Material],
    col: bpy.types.Collection,
) -> bpy.types.Object:
    """Exterior Yak-3 cockpit tub, seat, armour, PBP-1A sight & seated 1944 VVS pilot (hidden in hero cockpit)."""
    # Positioned strictly inside canopy cutout (y in [-1.58, -0.05], |x| <= 0.25, helmet crown z=0.77 < glass 0.817)
    parts = [
        box("ExtCockpitFloor", (0.0, -0.78, -0.10), (0.46, 1.10, 0.035), col, mats["interior_a14"]),
        box("ExtCockpitWallL", (-0.24, -0.78, 0.18), (0.028, 1.10, 0.54), col, mats["interior_a14"]),
        box("ExtCockpitWallR", (0.24, -0.78, 0.18), (0.028, 1.10, 0.54), col, mats["interior_a14"]),
        box("ExtCockpitRear", (0.0, -1.32, 0.24), (0.46, 0.035, 0.62), col, mats["interior_a14"]),
        box("ExtCockpitFront", (0.0, -0.22, 0.18), (0.46, 0.035, 0.54), col, mats["interior_a14"]),
        box("ExtCoaming", (0.0, -0.20, 0.56), (0.42, 0.16, 0.045), col, mats["cockpit_dark"],
            rotation=(math.radians(-8.0), 0.0, 0.0)),
        box("ExtPanel", (0.0, -0.24, 0.40), (0.40, 0.035, 0.30), col, mats["cockpit_dark"],
            rotation=(math.radians(-6.0), 0.0, 0.0)),
        box("ExtSeatPan", (0.0, -0.96, 0.03), (0.34, 0.30, 0.045), col, mats["interior_a14"]),
        box("ExtSeatBack", (0.0, -1.12, 0.27), (0.34, 0.035, 0.42), col, mats["interior_a14"],
            rotation=(math.radians(10.0), 0.0, 0.0)),
        box("ExtSeatArmour", (0.0, -1.17, 0.36), (0.34, 0.020, 0.48), col, mats["cockpit_dark"]),
        box("ExtSightBase", (0.0, -0.26, 0.61), (0.075, 0.10, 0.055), col, mats["cockpit_dark"]),
        box("ExtSightGlass", (0.0, -0.30, 0.68), (0.080, 0.008, 0.070), col, mats["glass"],
            rotation=(math.radians(40.0), 0.0, 0.0)),
        cylinder_between("ExtStick", (0.0, -0.58, -0.06), (0.0, -0.62, 0.28), 0.017, col, mats["cockpit_dark"], vertices=10),
    ]
    # Seated 1944 VVS Fighter Pilot (helmet crown Z = 0.770 m safely below canopy crown 0.817 m)
    parts.append(tube_from_points("PilotTorso", [
        (0.0, -0.96, 0.10), (0.0, -0.98, 0.30), (0.0, -1.00, 0.48),
    ], 0.120, col, mats["pilot_suit"], resolution=1))
    parts.append(box("PilotShoulders", (0.0, -1.00, 0.46), (0.31, 0.13, 0.095), col, mats["pilot_suit"]))
    for s in (-1.0, 1.0):
        parts.append(box(f"PilotHarness_{s:+.0f}", (s * 0.074, -0.90, 0.34),
                         (0.028, 0.018, 0.26), col, mats["harness"], rotation=(math.radians(-8.0), 0.0, 0.0)))
        parts.append(cylinder_between(f"PilotThigh_{s:+.0f}", (s * 0.085, -0.92, 0.10),
                                      (s * 0.090, -0.66, 0.08), 0.052, col, mats["pilot_suit"], vertices=10))
        parts.append(cylinder_between(f"PilotShin_{s:+.0f}", (s * 0.090, -0.66, 0.08),
                                      (s * 0.090, -0.40, -0.02), 0.042, col, mats["pilot_suit"], vertices=10))
    parts.append(cylinder_between("PilotArmR_Up", (0.14, -0.98, 0.45), (0.12, -0.80, 0.30), 0.038, col, mats["pilot_suit"], vertices=10))
    parts.append(cylinder_between("PilotArmR_Lo", (0.12, -0.80, 0.30), (0.02, -0.62, 0.29), 0.032, col, mats["pilot_suit"], vertices=10))
    parts.append(cylinder("PilotGloveR", (0.01, -0.62, 0.29), 0.030, 0.055, col, mats["leather"], axis=(0.0, 1.0, 0.0), vertices=10))
    parts.append(cylinder_between("PilotArmL_Up", (-0.14, -0.98, 0.45), (-0.18, -0.80, 0.32), 0.038, col, mats["pilot_suit"], vertices=10))
    parts.append(cylinder_between("PilotArmL_Lo", (-0.18, -0.80, 0.32), (-0.19, -0.56, 0.36), 0.032, col, mats["pilot_suit"], vertices=10))
    parts.append(cylinder("PilotGloveL", (-0.19, -0.56, 0.36), 0.030, 0.055, col, mats["leather"], axis=(0.0, 1.0, 0.0), vertices=10))
    parts.append(cylinder("PilotScarf", (0.0, -0.99, 0.54), 0.068, 0.045, col, mats["pilot_scarf"], axis=(0.0, 0.0, 1.0), vertices=14))
    parts.append(cylinder("PilotNeck", (0.0, -0.98, 0.58), 0.046, 0.048, col, mats["pilot_skin"], axis=(0.0, 0.0, 1.0), vertices=12))
    head_rings = [
        [(rx * math.cos(a), -0.93 + ry * math.sin(a), hz) for a in (math.tau * i / 16 for i in range(16))]
        for hz, rx, ry in (
            (0.595, 0.064, 0.074), (0.638, 0.085, 0.096), (0.684, 0.088, 0.102),
            (0.728, 0.078, 0.092), (0.758, 0.048, 0.058), (0.770, 0.016, 0.020),
        )
    ]
    parts.append(loft("PilotHelmet", head_rings, col, mats["leather"], cap_start=True, cap_end=True, split_angle_deg=45.0))
    for s in (-1.0, 1.0):
        parts.append(cylinder(f"PilotGoggles_{s:+.0f}", (s * 0.028, -0.835, 0.700),
                              0.018, 0.020, col, mats["cockpit_dark"], axis=(0.0, 1.0, 0.0), vertices=12))
    out = join_objects(parts, "CanopyFrameLegacy", col)
    uv_unwrap_all([out])
    return out


def build_cowl_gun_troughs_and_barrels(
    mats: dict[str, bpy.types.Material],
    col: bpy.types.Collection,
) -> list[bpy.types.Object]:
    """Build symmetric twin 12.7 mm Berezin UBS upper-cowl gun troughs & barrels + 20 mm ShVAK hub barrel."""
    parts: list[bpy.types.Object] = []
    # Twin 12.7 mm Berezin UBS synchronized cowl guns (standard late-1944 Yak-3 fit):
    # Trough recess on upper nose cowling at x = +-0.115, y = 1.65..2.22, z = 0.495..0.525
    for sign, sfx in ((-1.0, "L"), (1.0, "R")):
        gx = sign * 0.115
        parts.append(
            cylinder_between(
                f"UbsBarrel_{sfx}",
                (gx, 1.68, 0.505),
                (gx, 2.08, 0.500),
                0.014,
                col,
                mats["gun_metal"],
                vertices=12,
            )
        )
        parts.append(
            cylinder_between(
                f"UbsMuzzleRing_{sfx}",
                (gx, 2.04, 0.500),
                (gx, 2.11, 0.499),
                0.018,
                col,
                mats["dark"],
                vertices=12,
            )
        )
        parts.append(
            box(
                f"UbsBlastTrough_{sfx}",
                (gx, 1.98, 0.498),
                (0.044, 0.52, 0.016),
                col,
                mats["dark"],
                rotation=(math.radians(-4.5), 0.0, 0.0),
            )
        )
    # 20 mm ShVAK hub cannon muzzle tube (protruding cleanly from spinner tip, static — does NOT spin!)
    parts.append(
        cylinder_between(
            "ShvakHubBarrel",
            (0.0, 3.22, 0.095),
            (0.0, 3.390, 0.095),
            0.022,
            col,
            mats["gun_metal"],
            vertices=16,
        )
    )
    parts.append(
        cylinder_between(
            "ShvakHubBore",
            (0.0, 3.375, 0.095),
            (0.0, 3.393, 0.095),
            0.013,
            col,
            mats["exhaust_bore"],
            vertices=12,
        )
    )
    for p in parts:
        ensure_box_uvs(p)
    return parts


def build_cooler_and_rad_cores(
    mats: dict[str, bpy.types.Material],
    col: bpy.types.Collection,
) -> list[bpy.types.Object]:
    """Recessed dark honeycomb radiator cores for flush wing-root oil coolers & tucked ventral water radiator."""
    parts: list[bpy.types.Object] = []
    # Wing-root oil cooler honeycomb matrices (tucked inside flush root intakes at |x|=0.62, y=+1.35)
    for sign, sfx in ((-1.0, "L"), (1.0, "R")):
        parts.append(
            box(
                f"OilCoolerCore_{sfx}",
                (sign * 0.622, 1.32, -0.422),
                (0.34, 0.14, 0.16),
                col,
                mats["rad_core"],
            )
        )
    # Ventral water radiator honeycomb face (tucked under fuselage belly at y=+0.08, z=-0.85)
    parts.append(
        box(
            "VentralRadCore",
            (0.0, 0.06, -0.845),
            (0.46, 0.14, 0.21),
            col,
            mats["rad_core"],
        )
    )
    for p in parts:
        ensure_box_uvs(p)
    return parts


def main() -> None:
    fast = os.environ.get("AIRCRAFT_FAST") == "1"
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=SRC_GLB)

    # Immediately strip ALL third-party materials, images, and UVs!
    for o in list(bpy.data.objects):
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)
            continue
        o.data.materials.clear()
        while len(o.data.uv_layers) > 0:
            o.data.uv_layers.remove(o.data.uv_layers[-1])
    for m in list(bpy.data.materials):
        bpy.data.materials.remove(m, do_unlink=True)
    for im in list(bpy.data.images):
        bpy.data.images.remove(im, do_unlink=True)

    # Transform to Iron Skies Blender datum (+Y nose, +X starboard, +Z up, CoG at origin)
    rot_z = Matrix.Rotation(math.pi, 4, "Z")
    rot_x = Matrix.Rotation(math.radians(LEVEL_PITCH_DEG), 4, "X")
    base_xform = Matrix.Translation(SHIFT_COG) @ Matrix.Scale(SCALE_FACTOR, 4) @ rot_x @ rot_z

    by_name: dict[str, bpy.types.Object] = {}
    for o in list(bpy.data.objects):
        if o.type != "MESH":
            continue
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = Matrix.Identity(4)
        o.data.transform(base_xform @ mw)
        o.data.update()
        set_smooth_shading(o)
        by_name[o.name] = o

    scene = bpy.context.scene
    col_ext = bpy.data.collections.new("Exterior")
    col_cock = bpy.data.collections.new("Cockpit")
    col_tmp = bpy.data.collections.new("TmpClassify")
    scene.collection.children.link(col_ext)
    scene.collection.children.link(col_cock)
    scene.collection.children.link(col_tmp)

    mats = create_common_materials(TEX_DIR, "yak3", load_airframe=False)
    mats["wheel_well"] = material("wheel_well", (0.14, 0.16, 0.17), roughness=0.68, metallic=0.18, double_sided=True)
    mats["rad_core"] = material("rad_core", (0.035, 0.035, 0.038), roughness=0.78, metallic=0.40)
    mats["interior_a14"] = material("interior_a14", (0.145, 0.165, 0.175), roughness=0.70, metallic=0.10)
    mats["leather"] = material("leather", (0.080, 0.036, 0.020), roughness=0.66, metallic=0.02)
    mats["harness"] = material("harness", (0.24, 0.21, 0.13), roughness=0.90, metallic=0.0)
    mats["pilot_suit"] = material("pilot_suit", (0.105, 0.115, 0.080), roughness=0.86, metallic=0.0)
    mats["pilot_skin"] = material("pilot_skin", (0.42, 0.27, 0.20), roughness=0.62, metallic=0.0)
    mats["pilot_scarf"] = material("pilot_scarf", (0.72, 0.70, 0.64), roughness=0.72, metallic=0.0)

    # -----------------------------------------------------------------------
    # 1. Classify welded islands from 'aileron' (painted top/bottom skins)
    # -----------------------------------------------------------------------
    ail_islands = separate_welded_islands(by_name["aileron"], col_tmp, weld_dist=0.001, prefix="Ail")
    bpy.data.objects.remove(by_name["aileron"], do_unlink=True)

    fuse_parts: list[bpy.types.Object] = []
    wing_parts: list[bpy.types.Object] = []
    stab_parts: list[bpy.types.Object] = []
    fin_rud_parts: list[bpy.types.Object] = []
    dropped_ribs = 0

    for o in ail_islands:
        mn, mx = obj_bbox(o)
        c = (mn + mx) * 0.5
        d = mx - mn
        # Drop planar internal X-rib discs & narrow hinge-slot strips
        if d.x < 0.003 and len(o.data.polygons) <= 70:
            bpy.data.objects.remove(o, do_unlink=True)
            dropped_ribs += 1
            continue
        # Drop thin chordwise hinge-slot seam strips (34 faces)
        if len(o.data.polygons) <= 36 and d.z < 0.20 and (abs(c.x) > 0.20):
            bpy.data.objects.remove(o, do_unlink=True)
            dropped_ribs += 1
            continue
        # Rudder trim tab tiny plates at y < -4.75, z > 0.75
        if abs(c.x) < 0.03 and mx.y < -4.75 and mn.z > 0.70:
            fin_rud_parts.append(o)
            continue
        # Horizontal tailplane + elevators + tips + root (y < -3.30, z > 0.28)
        if mx.y < -3.30 and mn.z > 0.28:
            stab_parts.append(o)
            continue
        # Main wings + raw ailerons + wingtips (y > -1.35 and |x| reaches > 0.80)
        if (mx.x > 0.80 or mn.x < -0.80) and mn.y > -1.35 and mx.y < 1.60:
            wing_parts.append(o)
            continue
        # Fuselage top, bottom, nose/tail bulkheads, canopy rear top fairing, lower cowl scoops
        fuse_parts.append(o)

    # -----------------------------------------------------------------------
    # 2. Classify welded islands from 'canopy_fairing' (fuselage sides, fin, rudder)
    # -----------------------------------------------------------------------
    cf_islands = separate_welded_islands(by_name["canopy_fairing"], col_tmp, weld_dist=0.001, prefix="Cf")
    bpy.data.objects.remove(by_name["canopy_fairing"], do_unlink=True)

    for o in cf_islands:
        mn, mx = obj_bbox(o)
        c = (mn + mx) * 0.5
        d = mx - mn
        # Drop horizontal internal fin bottom rib (dz < 0.004 at z ~ 0.21)
        if d.z < 0.004 and mx.y < -3.50:
            bpy.data.objects.remove(o, do_unlink=True)
            continue
        # Vertical fin & rudder (y < -3.55 and z > 0.20)
        if mx.y < -3.50 and mn.z > 0.19:
            fin_rud_parts.append(o)
        else:
            fuse_parts.append(o)

    # -----------------------------------------------------------------------
    # 3. Classify 'canopy_glass' (keep single-walled outer bubble, drop internal raw armour box)
    # -----------------------------------------------------------------------
    cg_islands = separate_welded_islands(by_name["canopy_glass"], col_tmp, weld_dist=0.0005, prefix="Cg")
    bpy.data.objects.remove(by_name["canopy_glass"], do_unlink=True)
    outer_glass_obj = max(cg_islands, key=lambda o: len(o.data.polygons))
    for o in cg_islands:
        if o is not outer_glass_obj:
            bpy.data.objects.remove(o, do_unlink=True)

    # Ensure strictly outward normals on single-walled outer bubble glass
    bm_g = bmesh.new()
    bm_g.from_mesh(outer_glass_obj.data)
    bm_g.normal_update()
    for f in bm_g.faces:
        fc = f.calc_center_median()
        out_dir = Vector((fc.x, (fc.y + 0.80) * 0.25, fc.z - 0.35))
        if f.normal.dot(out_dir) < 0.0:
            f.normal_flip()
    bm_g.to_mesh(outer_glass_obj.data)
    bm_g.free()
    outer_glass_obj.data.update()
    set_smooth_shading(outer_glass_obj)

    # -----------------------------------------------------------------------
    # 4. Classify 'spinner_0.00' (keep outer cone shells, strip internal bulkhead discs)
    # -----------------------------------------------------------------------
    sp_islands = separate_welded_islands(by_name["spinner_0.00"], col_tmp, weld_dist=0.001, prefix="Sp")
    bpy.data.objects.remove(by_name["spinner_0.00"], do_unlink=True)
    spinner_keep = []
    for o in sp_islands:
        mn, mx = obj_bbox(o)
        if (mx.y - mn.y) > 0.004:
            spinner_keep.append(o)
        else:
            bpy.data.objects.remove(o, do_unlink=True)
    spinner_obj = join_objects(spinner_keep, "Spinner", col_ext)
    weld_and_orient(spinner_obj, dist=0.002)

    # -----------------------------------------------------------------------
    # 5. 'nav_tail' -> keep for rudder attachment
    # -----------------------------------------------------------------------
    nav_tail_obj = by_name["nav_tail"]
    nav_tail_obj.name = "TailNavLight"

    # -----------------------------------------------------------------------
    # 6. Strictly WHITELIST islands from 'belly_rad_flap' (strips 100% floating 3D decals & cockpit junk!)
    # -----------------------------------------------------------------------
    brf_islands = separate_welded_islands(by_name["belly_rad_flap"], col_tmp, weld_dist=0.0015, prefix="Brf")
    bpy.data.objects.remove(by_name["belly_rad_flap"], do_unlink=True)

    prop_blades_parts: list[bpy.types.Object] = []
    tyre_l_parts, hub_l_parts, strut_l_parts, door_l_parts = [], [], [], []
    tyre_r_parts, hub_r_parts, strut_r_parts, door_r_parts = [], [], [], []
    inner_door_parts: list[bpy.types.Object] = []
    tw_tyre_parts, tw_hub_parts, tw_fork_parts, tw_door_parts = [], [], [], []
    oil_cooler_parts: list[bpy.types.Object] = []
    ventral_rad_parts: list[bpy.types.Object] = []
    rad_flap_parts: list[bpy.types.Object] = []
    exhaust_stack_parts: list[bpy.types.Object] = []
    exhaust_bore_parts: list[bpy.types.Object] = []
    exhaust_trough_parts: list[bpy.types.Object] = []
    pitot_parts: list[bpy.types.Object] = []
    canopy_frame_parts: list[bpy.types.Object] = []
    discarded_decals_and_junk = 0

    for o in brf_islands:
        mn, mx = obj_bbox(o)
        c = (mn + mx) * 0.5
        d = mx - mn
        nf = len(o.data.polygons)

        # 6a. 3x Propeller blades (y in [+2.82, +3.06], spanning up to z=+1.52)
        if mn.y > 2.80 and mx.y < 3.12 and nf > 500:
            prop_blades_parts.append(o)
            continue

        # 6b. Discard raw ShVAK tiny nub (we author crisp static ShVAK barrel + dark bore)
        if mn.y > 3.30:
            bpy.data.objects.remove(o, do_unlink=True)
            continue

        # 6c. Main wheels (tyre + alloy hub) & main gear struts/doors (|x| in [0.70, 1.56], y in [-0.45, +1.08], z < -0.35)
        if 0.70 < abs(c.x) < 1.56 and -0.45 < c.y < 1.08 and mx.z < -0.35:
            is_left = c.x < 0.0
            if 0.54 < d.y < 0.66 and 0.54 < d.z < 0.66 and nf > 1000:
                (tyre_l_parts if is_left else tyre_r_parts).append(o)
            elif 0.30 < d.y < 0.40 and 0.30 < d.z < 0.40 and nf > 200:
                (hub_l_parts if is_left else hub_r_parts).append(o)
            elif abs(c.x) > 1.38 and d.z > 0.52 and d.x < 0.06:
                # Outer strut/wheel fairing doors -> GearDoorsL/R
                (door_l_parts if is_left else door_r_parts).append(o)
            elif abs(c.x) < 0.96 and d.x < 0.03 and d.y > 0.24:
                # Inner wing bay doors -> painted AMT-7 underside
                inner_door_parts.append(o)
            else:
                # Struts, axles, diagonal retraction jacks (handle slight raw L/R asymmetry below)
                (strut_l_parts if is_left else strut_r_parts).append(o)
            continue

        # 6d. Tailwheel (tyre + hub + fork + bay doors)
        if abs(c.x) < 0.16 and -4.35 < c.y < -3.90 and mx.z < -0.14:
            if 0.26 < d.y < 0.35 and 0.26 < d.z < 0.35 and nf > 1000:
                tw_tyre_parts.append(o)
            elif 0.14 < d.y < 0.21 and 0.14 < d.z < 0.21 and nf > 200:
                tw_hub_parts.append(o)
            elif abs(c.x) > 0.04 and d.x < 0.025 and d.y > 0.14:
                tw_door_parts.append(o)
            else:
                tw_fork_parts.append(o)
            continue

        # 6e. Signature flush wing-root oil cooler intakes + splitters (0.38 < |c.x| < 0.88, y in [+0.68, +1.60], z in [-0.62, -0.24])
        if 0.38 < abs(c.x) < 0.88 and 0.68 < c.y < 1.60 and -0.62 < c.z < -0.24:
            oil_cooler_parts.append(o)
            continue

        # 6f. Tucked ventral water radiator bath & articulated exit flap
        if abs(c.x) < 0.32 and -1.65 < c.y < 0.30 and mx.z < -0.66:
            if c.y < -1.25:
                rad_flap_parts.append(o)
            else:
                ventral_rad_parts.append(o)
            continue

        # 6g. 6x Recessed VK-105PF2 exhaust stubs & dark bores + backing trough per side
        #     Keep the 6 authentic forward cylinder stations (y > +1.34 -> 6 per bank, 12 total!)
        if 0.34 < abs(c.x) < 0.56 and 1.15 < c.y < 2.55 and 0.08 < c.z < 0.26:
            if d.y > 0.80:
                # Recessed exhaust trough backing plate
                exhaust_trough_parts.append(o)
            elif c.y > 1.34:
                # 6 forward stacks (56f) and 6 bores (48f) per side (skip 7th rearmost raw stub at y~1.28)
                if nf >= 52:
                    exhaust_stack_parts.append(o)
                else:
                    exhaust_bore_parts.append(o)
            else:
                bpy.data.objects.remove(o, do_unlink=True)
            continue

        # 6h. Starboard wing pitot tube
        if c.x > 1.95 and c.y > 1.00 and d.y > 0.80:
            pitot_parts.append(o)
            continue

        # 6i. External canopy framing bars (exclude internal windscreen bolster/shelf & mid-windscreen arch)
        if mn.z > 0.36 and -1.78 < mn.y and mx.y < 0.14 and abs(c.x) < 0.38 and (d.x > 0.44 or d.y > 1.60):
            is_ws_bolster = (d.z < 0.08 and mn.y > -0.26 and mx.y < 0.01)
            is_ws_mid_arch = (-0.26 < c.y < -0.16 and d.y < 0.08)
            if is_ws_bolster or is_ws_mid_arch:
                bpy.data.objects.remove(o, do_unlink=True)
                discarded_decals_and_junk += 1
            else:
                canopy_frame_parts.append(o)
            continue

        # Everything else (ALL floating 3D stars / "18" / white stripes / raw cockpit junk / asymmetric cowl trough) -> STRIP!
        bpy.data.objects.remove(o, do_unlink=True)
        discarded_decals_and_junk += 1

    print(
        f"[yak3] classified: fuse={len(fuse_parts)} wing={len(wing_parts)} stab={len(stab_parts)} "
        f"fin_rud={len(fin_rud_parts)} prop={len(prop_blades_parts)} oil={len(oil_cooler_parts)} "
        f"rad={len(ventral_rad_parts)}+{len(rad_flap_parts)} exh={len(exhaust_stack_parts)}+{len(exhaust_bore_parts)} "
        f"cframe={len(canopy_frame_parts)} dropped_ribs={dropped_ribs} stripped_decals_junk={discarded_decals_and_junk}"
    )

    # -----------------------------------------------------------------------
    # 7. Assemble & weld Fuselage (Front / Center / Rear)
    # -----------------------------------------------------------------------
    fuse_env = join_objects([duplicate_mesh(p, p.name + "_env", col_tmp) for p in fuse_parts], "FuseEnv", col_tmp)
    weld_and_orient(fuse_env, dist=0.002)

    fuse_all = join_objects(fuse_parts, "FuseAll", col_ext)
    weld_and_orient(fuse_all, dist=0.002)
    decimate(fuse_all, 0.34)

    # Ensure strictly outward fuselage normals
    bm_fo = bmesh.new()
    bm_fo.from_mesh(fuse_all.data)
    bm_fo.normal_update()
    for f in bm_fo.faces:
        fc = f.calc_center_median()
        radial = Vector((fc.x, 0.0, fc.z - 0.05))
        if radial.length > 0.05 and f.normal.dot(radial) < -0.20:
            f.normal_flip()
    bm_fo.to_mesh(fuse_all.data)
    bm_fo.free()
    fuse_all.data.update()

    f_front, fuse_mid_aft = bisect_split(
        fuse_all, "FuselageFront", "FuseMidAft", (0.0, FUSE_CUT_FWD_Y, 0.0), (0.0, 1.0, 0.0), col_ext, keep_normals_from=fuse_env
    )
    f_center, f_rear = bisect_split(
        fuse_mid_aft, "FuselageCenter", "FuselageRear", (0.0, FUSE_CUT_AFT_Y, 0.0), (0.0, 1.0, 0.0), col_ext, keep_normals_from=fuse_env
    )
    bpy.data.objects.remove(fuse_all, do_unlink=True)
    bpy.data.objects.remove(fuse_mid_aft, do_unlink=True)

    # -----------------------------------------------------------------------
    # 8. Assemble Fin & Forward-Raked (-11.92 deg) Rudder
    # -----------------------------------------------------------------------
    fin_env = join_objects([duplicate_mesh(p, p.name + "_fenv", col_tmp) for p in fin_rud_parts], "FinEnv", col_tmp)
    weld_and_orient(fin_env, dist=0.002)
    fin_static = join_objects(fin_rud_parts, "Fin", col_ext)
    weld_and_orient(fin_static, dist=0.002)
    decimate(fin_static, 0.50)

    rudder_obj, fin_cove, rudder_axis, rudder_piv = rebuild_yak3_rudder(
        fin_static, fin_env, col_ext, mats["airframe"],
    )
    fin_obj = join_objects([fin_static, fin_cove], "Fin", col_ext)

    # Attach tail nav light cleanly to Rudder (it rides on rudder TE)
    apply_material(nav_tail_obj, mats["tail_lens"])
    ensure_box_uvs(nav_tail_obj)
    repivot_and_parent(nav_tail_obj, obj_center(nav_tail_obj), rudder_obj)

    # -----------------------------------------------------------------------
    # 9. Assemble Wings + Exact Bisected AileronL/R & Split FlapL/R + Carved Wheel Wells
    # -----------------------------------------------------------------------
    wing_env = join_objects([duplicate_mesh(p, p.name + "_wenv", col_tmp) for p in wing_parts], "WingEnv", col_tmp)
    weld_and_orient(wing_env, dist=0.0025, drop_internal_x_ribs=(0.0, 2.96, 4.265))

    wing_all = join_objects(wing_parts, "WingAll", col_ext)
    weld_and_orient(wing_all, dist=0.0025, drop_internal_x_ribs=(0.0, 2.96, 4.265))
    decimate(wing_all, 0.50)

    wing_r, wing_l = bisect_split(wing_all, "WingR", "WingL", (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), col_ext)
    bpy.data.objects.remove(wing_all, do_unlink=True)

    # Ailerons: |x| = 2.97..4.26 m (matching Yak-3 outer aileron span & rounded fixed wingtips outboard)
    ail_hy_root_l, ail_hy_tip_l = chord_fraction_hinge([wing_env], -1.0, 2.97, 4.26, 0.74, y_probe=0.35)
    ail_hy_root_r, ail_hy_tip_r = chord_fraction_hinge([wing_env], +1.0, 2.97, 4.26, 0.74, y_probe=0.35)
    ail_hy_root = 0.5 * (ail_hy_root_l + ail_hy_root_r)
    ail_hy_tip = 0.5 * (ail_hy_tip_l + ail_hy_tip_r)
    surf_ail_l = rebuild_trailing_surface(
        "AileronL", -1.0, 2.97, 4.26, ail_hy_root, ail_hy_tip,
        [wing_l], [wing_env], col_ext, mats["airframe"],
        gap=0.006, end_gap=0.010, n_span=14, n_chord=8, te_fit_degree=1,
    )
    surf_ail_r = rebuild_trailing_surface(
        "AileronR", +1.0, 2.97, 4.26, ail_hy_root, ail_hy_tip,
        [wing_r], [wing_env], col_ext, mats["airframe"],
        gap=0.006, end_gap=0.010, n_span=14, n_chord=8, te_fit_degree=1,
    )

    # Flaps: |x| = 0.58..2.94 m (Yak-3 split landing flaps from wing-root fillet edge to aileron root)
    flp_hy_root_l, flp_hy_tip_l = chord_fraction_hinge([wing_env], -1.0, 0.58, 2.94, 0.80, y_probe=0.35)
    flp_hy_root_r, flp_hy_tip_r = chord_fraction_hinge([wing_env], +1.0, 0.58, 2.94, 0.80, y_probe=0.35)
    flp_hy_root = 0.5 * (flp_hy_root_l + flp_hy_root_r)
    flp_hy_tip = 0.5 * (flp_hy_tip_l + flp_hy_tip_r)
    surf_flp_l = rebuild_trailing_surface(
        "FlapL", -1.0, 0.58, 2.94, flp_hy_root, flp_hy_tip,
        [wing_l], [wing_env], col_ext, mats["airframe"],
        gap=0.006, end_gap=0.010, n_span=16, n_chord=8, te_fit_degree=None,
    )
    surf_flp_r = rebuild_trailing_surface(
        "FlapR", +1.0, 0.58, 2.94, flp_hy_root, flp_hy_tip,
        [wing_r], [wing_env], col_ext, mats["airframe"],
        gap=0.006, end_gap=0.010, n_span=16, n_chord=8, te_fit_degree=None,
    )

    tuck_cove_inside_skin(surf_ail_l.cove, wing_l, inset=0.008)
    tuck_cove_inside_skin(surf_ail_r.cove, wing_r, inset=0.008)
    tuck_cove_inside_skin(surf_flp_l.cove, wing_l, inset=0.008)
    tuck_cove_inside_skin(surf_flp_r.cove, wing_r, inset=0.008)

    wing_main = join_objects(
        [wing_l, wing_r, surf_ail_l.cove, surf_ail_r.cove, surf_flp_l.cove, surf_flp_r.cove],
        "WingMain", col_ext,
    )
    # Carve recessed circular wheel bays + leg troughs into lower inner wing
    well_hw_parts = carve_yak3_wheel_wells(wing_main, mats, col_ext)

    # Flush wing-root oil cooler intakes (join into WingMain with tag 1 so they share seamless paint!)
    oil_coolers = join_objects(oil_cooler_parts, "OilCoolers", col_ext)
    weld_and_orient(oil_coolers, dist=0.002)
    wing_main = join_objects([wing_main, oil_coolers], "WingMain", col_ext)

    # -----------------------------------------------------------------------
    # 10. Horizontal Tailplane + Exact Bisected ElevatorL/R
    # -----------------------------------------------------------------------
    tail_env = join_objects([duplicate_mesh(p, p.name + "_tenv", col_tmp) for p in stab_parts], "TailEnv", col_tmp)
    weld_and_orient(tail_env, dist=0.002, drop_internal_x_ribs=(0.0, 0.20, 1.465))

    stab_all = join_objects(stab_parts, "TailplaneAll", col_ext)
    weld_and_orient(stab_all, dist=0.002, drop_internal_x_ribs=(0.0, 0.20, 1.465))
    decimate(stab_all, 0.46)

    stab_r, stab_l = bisect_split(stab_all, "StabR", "StabL", (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), col_ext)
    bpy.data.objects.remove(stab_all, do_unlink=True)

    el_hy_root_l, el_hy_tip_l = chord_fraction_hinge([tail_env], -1.0, 0.22, 1.38, 0.62, y_probe=-4.05)
    el_hy_root_r, el_hy_tip_r = chord_fraction_hinge([tail_env], +1.0, 0.22, 1.38, 0.62, y_probe=-4.05)
    el_hy_root = 0.5 * (el_hy_root_l + el_hy_root_r)
    el_hy_tip = 0.5 * (el_hy_tip_l + el_hy_tip_r)
    surf_el_l = rebuild_trailing_surface(
        "ElevatorL", -1.0, 0.22, 1.38, el_hy_root, el_hy_tip,
        [stab_l], [tail_env], col_ext, mats["airframe"],
        gap=0.005, end_gap=0.008, n_span=14, n_chord=8, te_fit_degree=None,
    )
    surf_el_r = rebuild_trailing_surface(
        "ElevatorR", +1.0, 0.22, 1.38, el_hy_root, el_hy_tip,
        [stab_r], [tail_env], col_ext, mats["airframe"],
        gap=0.005, end_gap=0.008, n_span=14, n_chord=8, te_fit_degree=None,
    )
    tuck_cove_inside_skin(surf_el_l.cove, stab_l, inset=0.006)
    tuck_cove_inside_skin(surf_el_r.cove, stab_r, inset=0.006)
    stab_obj = join_objects([stab_l, stab_r, surf_el_l.cove, surf_el_r.cove], "Tailplane", col_ext)

    ail_l, ail_r = surf_ail_l.obj, surf_ail_r.obj
    flp_l, flp_r = surf_flp_l.obj, surf_flp_r.obj
    elev_l, elev_r = surf_el_l.obj, surf_el_r.obj

    # Apply EdgeSplit modifiers on rebuilt control surfaces before UV packing
    for surf_o in (ail_l, ail_r, flp_l, flp_r, elev_l, elev_r):
        bpy.ops.object.select_all(action="DESELECT")
        surf_o.select_set(True)
        bpy.context.view_layer.objects.active = surf_o
        for mod in list(surf_o.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)

    # Ventral water radiator bath (painted AMT-7) + articulated RadiatorFlap!
    ventral_rad = join_objects(ventral_rad_parts, "VentralRadiator", col_ext)
    rad_flap = join_objects(rad_flap_parts, "RadiatorFlap", col_ext)
    rf_mn, rf_mx = obj_bbox(rad_flap)
    rf_hinge = Vector((0.0, rf_mx.y, 0.5 * (rf_mn.z + rf_mx.z)))
    rad_flap.data.transform(Matrix.Translation(-rf_hinge))
    rad_flap.location = rf_hinge
    rad_flap.data.update()

    inner_doors = join_objects(inner_door_parts, "InnerGearBayDoors", col_ext)
    tw_doors = join_objects(tw_door_parts, "TailWheelDoors", col_ext)

    # Clean up temporary envelopes (keep col_tmp parts until sections 11-14 move them to col_ext)
    for env_o in (fuse_env, fin_env, wing_env, tail_env):
        bpy.data.objects.remove(env_o, do_unlink=True)

    # -----------------------------------------------------------------------
    # 11. Split Canopy Glass & Frame into Windscreen / Sliding CanopyHood / Fixed Rear
    # -----------------------------------------------------------------------
    canopy_ws_glass, canopy_aft_glass = bisect_split(
        outer_glass_obj, "Canopy", "CanopyAftTmp", (0.0, CANOPY_WS_BOW_Y, 0.0), (0.0, 1.0, 0.0), col_ext
    )
    canopy_hood_glass, canopy_rear_glass = bisect_split(
        canopy_aft_glass, "CanopyHoodGlass", "RearCanopyGlass", (0.0, CANOPY_HOOD_AFT_Y, 0.0), (0.0, 1.0, 0.0), col_ext
    )
    bpy.data.objects.remove(outer_glass_obj, do_unlink=True)
    bpy.data.objects.remove(canopy_aft_glass, do_unlink=True)

    cframe_all = join_objects(canopy_frame_parts, "CanopyFrameAll", col_ext)
    decimate(cframe_all, 0.65)
    ws_frame_mesh, cf_aft_tmp = bisect_split(
        cframe_all, "WindscreenFrame", "CfAftTmp", (0.0, CANOPY_WS_BOW_Y, 0.0), (0.0, 1.0, 0.0), col_ext
    )
    # Strip any stray internal bolster/mid-arch/high-side-bar faces spanning the clear blown windscreen
    # opening (-0.345 < y < 0.010, z > 0.565), preserving the rear bow, front foot rim, and lower sill rails.
    bm_ws = bmesh.new()
    bm_ws.from_mesh(ws_frame_mesh.data)
    drop_ws = [
        f for f in bm_ws.faces
        if -0.345 < f.calc_center_median().y < 0.010 and f.calc_center_median().z > 0.565
    ]
    if drop_ws:
        bmesh.ops.delete(bm_ws, geom=drop_ws, context="FACES")
        bm_ws.to_mesh(ws_frame_mesh.data)
        ws_frame_mesh.data.update()
    bm_ws.free()

    hood_frame_mesh, rear_frame_mesh = bisect_split(
        cf_aft_tmp, "CanopyHoodFrame", "RearCanopyFrame", (0.0, CANOPY_HOOD_AFT_Y, 0.0), (0.0, 1.0, 0.0), col_ext
    )
    bpy.data.objects.remove(cframe_all, do_unlink=True)
    bpy.data.objects.remove(cf_aft_tmp, do_unlink=True)

    # -----------------------------------------------------------------------
    # 12. Propeller (Spinner + 3-blade VISh-105SV scaled radially to exact 3.00 m diameter)
    # -----------------------------------------------------------------------
    prop_blades = join_objects(prop_blades_parts, "PropellerBlades", col_ext)
    prop_hub = Vector((0.0, obj_center(prop_blades).y, obj_center(spinner_obj).z))
    # Weld split front/back blade halves and strip internal transverse tip-band cap discs
    # before light decimation so blade tips have crisp, artifact-free normals.
    weld_and_orient(prop_blades, dist=0.002)
    bm_pb = bmesh.new()
    bm_pb.from_mesh(prop_blades.data)
    bm_pb.normal_update()
    drop_pb = []
    for f in bm_pb.faces:
        fc = f.calc_center_median()
        rad = Vector((fc.x - prop_hub.x, 0.0, fc.z - prop_hub.z))
        r_len = rad.length
        if 0.45 < r_len < 1.42 and abs(f.normal.dot(rad / r_len)) > 0.85:
            drop_pb.append(f)
    if drop_pb:
        bmesh.ops.delete(bm_pb, geom=drop_pb, context="FACES")
    bmesh.ops.recalc_face_normals(bm_pb, faces=bm_pb.faces)
    bm_pb.to_mesh(prop_blades.data)
    bm_pb.free()
    prop_blades.data.update()
    decimate(prop_blades, 0.72)
    # Scale blades radially in (X, Z) around prop_hub to exact R = 1.500 m (3.00 m VISh-105SV)
    cur_r = max(math.hypot(v.co.x - prop_hub.x, v.co.z - prop_hub.z) for v in prop_blades.data.vertices)
    if cur_r > 0.5:
        r_scale = 1.500 / cur_r
        for v in prop_blades.data.vertices:
            v.co.x = prop_hub.x + (v.co.x - prop_hub.x) * r_scale
            v.co.z = prop_hub.z + (v.co.z - prop_hub.z) * r_scale
        prop_blades.data.update()

    # -----------------------------------------------------------------------
    # 13. Landing Gear (symmetrize starboard struts onto port so both oleos sit cleanly outboard!)
    # -----------------------------------------------------------------------
    tyre_l = join_objects(tyre_l_parts, "TyreMeshL", col_ext)
    tyre_r = join_objects(tyre_r_parts, "TyreMeshR", col_ext)
    hub_l = join_objects(hub_l_parts, "HubMeshL", col_ext)
    hub_r = join_objects(hub_r_parts, "HubMeshR", col_ext)
    door_r = join_objects(door_r_parts, "GearDoorsR", col_ext)
    # Mirror door_r and strut_r cleanly to port so L/R landing gear are 100% symmetric!
    for o in door_l_parts:
        bpy.data.objects.remove(o, do_unlink=True)
    door_l = mirror_object_x(door_r, "GearDoorsL", col_ext)
    strut_r = join_objects(strut_r_parts, "StrutMeshR", col_ext)
    for o in strut_l_parts:
        bpy.data.objects.remove(o, do_unlink=True)
    strut_l = mirror_object_x(strut_r, "StrutMeshL", col_ext)

    tw_tyre = join_objects(tw_tyre_parts, "TailWheelMesh", col_ext)
    tw_hub = join_objects(tw_hub_parts, "TailWheelHubMesh", col_ext)
    tw_fork = join_objects(tw_fork_parts, "TailGearForkMesh", col_ext)

    for m, r in ((tyre_l, 0.30), (tyre_r, 0.30), (tw_tyre, 0.30)):
        decimate(m, r)

    # -----------------------------------------------------------------------
    # 14. Static Hardware (6x recessed exhausts/side, static ShVAK + twin UBS guns, pitot, rad cores, nav lights)
    # -----------------------------------------------------------------------
    exh_stacks = join_objects(exhaust_stack_parts, "ExhaustStacks", col_ext)
    exh_bores = join_objects(exhaust_bore_parts, "ExhaustBores", col_ext)
    exh_trough = join_objects(exhaust_trough_parts, "ExhaustTroughs", col_ext)
    pitot_obj = join_objects(pitot_parts, "PitotTube", col_ext)
    gun_parts = build_cowl_gun_troughs_and_barrels(mats, col_ext)
    core_parts = build_cooler_and_rad_cores(mats, col_ext)

    # Subtle wingtip navigation light lenses (port red, starboard green)
    port_nav = box("PortNavLens", (-4.585, 0.22, -0.005), (0.024, 0.085, 0.022), col_ext, mats["port_lens"])
    stbd_nav = box("StbdNavLens", (+4.585, 0.22, -0.005), (0.024, 0.085, 0.022), col_ext, mats["starboard_lens"])

    apply_material(exh_stacks, mats["hot_steel"])
    apply_material(exh_bores, mats["exhaust_bore"])
    apply_material(exh_trough, mats["dark"])
    apply_material(pitot_obj, mats["metal_strut"])
    for p in (exh_stacks, exh_bores, exh_trough, pitot_obj, port_nav, stbd_nav, *well_hw_parts):
        ensure_box_uvs(p)
    ext_hw = join_objects(
        [exh_stacks, exh_bores, exh_trough, pitot_obj, port_nav, stbd_nav, *gun_parts, *core_parts, *well_hw_parts],
        "ExteriorHardware", col_ext,
    )

    # -----------------------------------------------------------------------
    # 15. Tag Painted Airframe Meshes, Pack Unified 4K UVMap, Bake & Synthesize PBR Skin!
    # -----------------------------------------------------------------------
    set_tag_attribute(wing_main, 1)
    set_tag_attribute(stab_obj, 5)
    set_tag_attribute(ventral_rad, 6)
    set_tag_attribute(inner_doors, 6)
    set_tag_attribute(tw_doors, 6)
    ext_static = join_objects([wing_main, stab_obj, ventral_rad, inner_doors, tw_doors], "ExteriorStatic", col_ext)

    for o, t in (
        (f_front, 0), (f_center, 0), (f_rear, 0),
        (ail_l, 2), (ail_r, 2), (elev_l, 2), (elev_r, 2), (rudder_obj, 2),
        (flp_l, 8), (flp_r, 8),
        (spinner_obj, 3),
        (ws_frame_mesh, 4), (hood_frame_mesh, 4), (rear_frame_mesh, 4),
        (door_l, 6), (door_r, 6), (rad_flap, 6),
        (fin_obj, 7),
    ):
        set_tag_attribute(o, t)

    painted = [
        f_front, f_center, f_rear, ext_static, fin_obj,
        ail_l, ail_r, flp_l, flp_r, elev_l, elev_r, rudder_obj,
        spinner_obj, ws_frame_mesh, hood_frame_mesh, rear_frame_mesh,
        door_l, door_r, rad_flap,
    ]
    if not fast:
        pack_shared_uv_atlas(painted, margin=0.0022)
        bake_buffers_and_ao(painted, CACHE_DIR, TEX_DIR, "yak3", size=4096, ao_size=1024, ao_samples=24)
        subprocess.check_call(["python3", SKIN_SCRIPT, CACHE_DIR, TEX_DIR])
        mats = create_common_materials(TEX_DIR, "yak3", load_airframe=True)
        mats["wheel_well"] = material("wheel_well", (0.14, 0.16, 0.17), roughness=0.68, metallic=0.18, double_sided=True)
        mats["rad_core"] = material("rad_core", (0.035, 0.035, 0.038), roughness=0.78, metallic=0.40)
        mats["interior_a14"] = material("interior_a14", (0.145, 0.165, 0.175), roughness=0.70, metallic=0.10)
        mats["leather"] = material("leather", (0.080, 0.036, 0.020), roughness=0.66, metallic=0.02)
        mats["harness"] = material("harness", (0.24, 0.21, 0.13), roughness=0.90, metallic=0.0)
        mats["pilot_suit"] = material("pilot_suit", (0.105, 0.115, 0.080), roughness=0.86, metallic=0.0)
        mats["pilot_skin"] = material("pilot_skin", (0.42, 0.27, 0.20), roughness=0.62, metallic=0.0)
        mats["pilot_scarf"] = material("pilot_scarf", (0.72, 0.70, 0.64), roughness=0.72, metallic=0.0)
    else:
        for o in painted:
            ensure_box_uvs(o)

    for o in painted:
        apply_material(o, mats["airframe"])
    for o in (canopy_ws_glass, canopy_hood_glass, canopy_rear_glass):
        apply_material(o, mats["glass"])
        ensure_box_uvs(o)
    apply_material(prop_blades, mats["prop_blade"])
    ensure_box_uvs(prop_blades)
    for o in (tyre_l, tyre_r, tw_tyre):
        apply_material(o, mats["tyre"])
        ensure_box_uvs(o)
    for o in (hub_l, hub_r, tw_hub):
        apply_material(o, mats["metal_hub"])
        ensure_box_uvs(o)
    for o in (strut_l, strut_r, tw_fork):
        apply_material(o, mats["metal_strut"])
        ensure_box_uvs(o)

    # -----------------------------------------------------------------------
    # 16. Build Contract Node Hierarchies (Propeller, CanopyHood, Gear, CockpitInterior)
    # -----------------------------------------------------------------------
    prop_root = empty_node("Propeller", prop_hub, col_ext)
    repivot_and_parent(spinner_obj, prop_hub, prop_root)
    repivot_and_parent(prop_blades, prop_hub, prop_root)

    hood_piv = obj_center(canopy_hood_glass)
    ch_root = empty_node("CanopyHood", hood_piv, col_ext)
    repivot_and_parent(canopy_hood_glass, hood_piv, ch_root)
    repivot_and_parent(hood_frame_mesh, hood_piv, ch_root)

    wheel_report = {}
    for side, tyre, hub, strut, door in (
        ("L", tyre_l, hub_l, strut_l, door_l),
        ("R", tyre_r, hub_r, strut_r, door_r),
    ):
        wh_piv = obj_center(tyre)
        top_piv = Vector((wh_piv.x, wh_piv.y, -0.35))
        asm = empty_node(f"GearAssembly{side}", top_piv, col_ext)
        mg = empty_node(f"GearMain{side}", top_piv, col_ext, parent=asm)
        ol = empty_node(f"GearOleo{side}", top_piv, col_ext, parent=mg)
        pi = empty_node(f"GearOleoPiston{side}", wh_piv, col_ext, parent=ol)
        wh = empty_node(f"GearWheel{side}", wh_piv, col_ext, parent=pi)
        th = empty_node(f"GearTyreHub{side}", wh_piv, col_ext, parent=wh)
        repivot_and_parent(strut, top_piv, mg)
        repivot_and_parent(door, top_piv, mg)
        mn_w, mx_w = obj_bbox(tyre)
        wheel_report[f"main_{side}"] = {
            "center_B": [round(v, 4) for v in wh_piv],
            "bottom_z_B": round(mn_w.z, 4),
            "ry": round(0.5 * (mx_w.y - mn_w.y), 4),
            "rz": round(0.5 * (mx_w.z - mn_w.z), 4),
        }
        repivot_and_parent(tyre, wh_piv, th)
        repivot_and_parent(hub, wh_piv, th)

    tw_piv = obj_center(tw_tyre)
    tw_top = Vector((0.0, tw_piv.y + 0.06, -0.14))
    twa = empty_node("GearAssemblyTail", tw_top, col_ext)
    twm = empty_node("GearTail", tw_top, col_ext, parent=twa)
    tww = empty_node("GearWheelTail", tw_piv, col_ext, parent=twm)
    twh = empty_node("GearTyreHubTail", tw_piv, col_ext, parent=tww)
    repivot_and_parent(tw_fork, tw_top, twm)
    mn_tw, mx_tw = obj_bbox(tw_tyre)
    wheel_report["tail"] = {
        "center_B": [round(v, 4) for v in tw_piv],
        "bottom_z_B": round(mn_tw.z, 4),
        "ry": round(0.5 * (mx_tw.y - mn_tw.y), 4),
        "rz": round(0.5 * (mx_tw.z - mn_tw.z), 4),
    }
    repivot_and_parent(tw_tyre, tw_piv, twh)
    repivot_and_parent(tw_hub, tw_piv, twh)

    # Cockpit interior fallback + exterior seated VVS pilot (hidden when hero cockpit active)
    ci_root = empty_node("CockpitInterior", (0.0, -0.78, 0.35), col_cock)
    empty_node("CockpitStatic", (0.0, -0.78, 0.35), col_cock, parent=ci_root)
    legacy_pilot = build_exterior_cockpit_legacy(mats, col_ext)
    legacy_pilot.parent = None
    add_fallback_floor(col_cock, mats, center=(0.0, -0.78, -0.12), size=(0.48, 1.05, 0.03))
    add_needle_stubs(col_cock, mats, origin=(0.0, -0.22, 0.42))
    empty_node("DamageSmokeAnchor", (0.0, 1.50, 0.10), col_ext)

    # Remove any leftover temporary collection/objects before export
    for o in list(col_tmp.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(col_tmp)

    # Consolidate check: triangulate n-gons (clean glTF tangents), ensure unified UVMap & zero transform
    bpy.context.view_layer.update()
    for o in bpy.data.objects:
        if o.type == "MESH":
            bm_tri = bmesh.new()
            bm_tri.from_mesh(o.data)
            ngons = [f for f in bm_tri.faces if len(f.verts) > 4]
            if ngons:
                bmesh.ops.triangulate(bm_tri, faces=ngons)
                bm_tri.to_mesh(o.data)
                o.data.update()
            bm_tri.free()
            ensure_box_uvs(o) if not o.data.uv_layers else None
            if o.parent is None and (o.rotation_euler != Vector((0.0, 0.0, 0.0)) or o.scale != Vector((1.0, 1.0, 1.0))):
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
        "Rudder": {"godot_axis": godot_axis(rudder_axis), "pivot_B": [round(v, 4) for v in rudder_piv]},
        "RadiatorFlap": {"pivot_B": [round(v, 4) for v in rf_hinge]},
        "Propeller": {"hub_B": [round(v, 4) for v in prop_hub]},
        "wheels": wheel_report,
        "gun_muzzles_body": {
            "shvak_20mm": [3.390, 0.000, -0.095],
            "ubs_127_L": [2.110, -0.115, -0.499],
            "ubs_127_R": [2.110, +0.115, -0.499],
        },
    }
    print("[yak3] KINEMATICS=" + json.dumps(kinematics_summary))

    mn_all = Vector((1e9, 1e9, 1e9))
    mx_all = Vector((-1e9, -1e9, -1e9))
    tris = 0
    for o in bpy.data.objects:
        if o.type == "MESH" and len(o.data.vertices) > 0:
            mn, mx = obj_bbox(o)
            for i in range(3):
                mn_all[i] = min(mn_all[i], mn[i])
                mx_all[i] = max(mx_all[i], mx[i])
            o.data.calc_loop_triangles()
            tris += len(o.data.loop_triangles)
    print(
        f"[yak3] tris={tris} min={tuple(round(x, 3) for x in mn_all)} "
        f"max={tuple(round(x, 3) for x in mx_all)} "
        f"size={tuple(round(mx_all[i] - mn_all[i], 3) for i in range(3))}"
    )


if __name__ == "__main__":
    main()
