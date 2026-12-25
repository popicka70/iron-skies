"""Build the photoreal Lavochkin La-7 exterior from the forensically vetted CC0 1.0 mgg8 GLB.

Adapts `/home/pavel/.cache/iron-skies/sketchfab-eastern-front-20261225/lavochkin_la-7.glb`
(mgg8 "airmuseums", CC0 1.0 Public Domain, Sketchfab `f96f49d5d37749138e58ecaefb76bf3f`,
SHA-256 `e6baedb6e101a0e9`) into the Iron Skies contract (+Y nose, +X starboard, +Z up,
CoG at origin, 9.80 m span x 8.67 m length):
- Immediately strips ALL 9 bundled mgg8 materials, 9 embedded textures, UVs, floating 3D
  decal polygons (stars / numerals), and raw low-poly cockpit interior junk.
- Rotates 180 deg around Z and levels -13.82 deg about X from ground stance to cruise
  flight datum, scales uniformly to exact 9.80 m span, and seats physical CoG at origin
  with thrust line at Z = 0.000 m.
- Preserves La-7 aerodynamic refinements over La-5FN:
  * Smooth unbroken upper nose cowling (no dorsal scoop — carburettor intake relocated
    into the port wing root leading edge, with recessed honeycomb intake core)
  * Oil cooler relocated aft under mid-fuselage belly (with recessed cooler matrix and
    clean exit flap)
  * Shvetsov ASh-82FN 14-cylinder twin-row radial engine behind radial cowl shutters,
    symmetric rear cowl cooling gills, and dual lower-flank exhaust ports
  * 3-blade VISh-105V 3.10 m propeller (`Propeller` -> `Spinner` + `PropellerBlades`)
  * 2x 20 mm ShVAK synchronized upper-nose cannon barrels & blast troughs
  * Teardrop sliding canopy split cleanly into `Canopy`/`WindscreenFrame`, sliding
    `CanopyHood` (`CanopyHoodGlass`/`CanopyHoodFrame`), and `RearCanopyGlass`/
    `RearCanopyFrame`, plus exterior-only `CanopyFrameLegacy` (VVS pilot & tub)
- Rebuilds exact straight-hinge `AileronL/R`, `FlapL/R`, `ElevatorL/R` via
  `hinged_surface.rebuild_trailing_surface` and vertical sternpost `Rudder` via exact
  plane bisection with sealed coves (`Pivot = Vec3F.Zero`).
- Carves recessed Soviet A-14 grey-steel main wheel wells and articulates 100% symmetric
  `GearMainL/R`/`GearOleoL/R`/`GearWheelL/R`/`GearDoorsL/R` (raising raw outer gear
  doors safely clear of ground contact) and `GearTail`/`GearWheelTail`.
- Packs unified 4K `UVMap`, bakes world pos/nrm/tag + Cycles AO, synthesizes 100%
  original Protected ADR-0015 1945 VVS Guards Fighter Regiment (176th GIAP / Berlin-era
  AMT-11/AMT-12/AMT-7, crimson nose cowl band & spinner, white tactical "27") PBR skin,
  and exports `game/assets/aircraft/la7/model/la7_lod0.glb`.

100% original builder & textures (Protected ADR-0015).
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
    "~/.cache/iron-skies/sketchfab-eastern-front-20261225/lavochkin_la-7.glb"
)
OUT_GLB = os.path.join(ROOT, "game/assets/aircraft/la7/model/la7_lod0.glb")
OUT_BLEND = os.path.join(ROOT, "art/aircraft/la7/la7.blend")
TEX_DIR = os.path.join(ROOT, "game/assets/aircraft/la7/model/textures")
CACHE_DIR = os.path.expanduser("~/.cache/iron-skies/agy-la7/skin_bake")
SKIN_SCRIPT = os.path.join(ROOT, "tools/blender/build_la7_skin.py")

# Exact La-7 datum transform from raw glTF-imported mgg8 mesh
LEVEL_PITCH_DEG = -13.82
SCALE_FACTOR = 9.800 / 9.7840  # 1.00163532 -> exact 9.800 m published La-7 span
SHIFT_COG = Vector((0.0, -1.920 * SCALE_FACTOR, -1.2227 * SCALE_FACTOR))

# Published VISh-105V 3-blade propeller diameter = 3.100 m (radius 1.550 m)
PROP_RADIUS = 1.550

# Exact canopy seam Y stations in final Iron Skies Blender coordinates
# Raw mgg8 windscreen aft bow sits at +1.285, sliding hood front bow at +1.185 -> split at +1.235
# Raw mgg8 sliding hood rear bow sits at +0.485, fixed rear bow at +0.125 -> split at +0.440
CANOPY_WS_BOW_Y = 1.235 * SCALE_FACTOR + SHIFT_COG.y        # ~ -0.6861 m
CANOPY_HOOD_AFT_Y = 0.440 * SCALE_FACTOR + SHIFT_COG.y      # ~ -1.4824 m
FUSE_CUT_FWD_Y = -0.265                                     # Just ahead of windscreen foot (-0.275 m)
FUSE_CUT_AFT_Y = -2.020                                     # Just behind fixed rear canopy (-1.978 m)

# Vertical sternpost rudder hinge (measured from raw mgg8 fin/rudder sharp seam at Y_raw = -3.165)
RUDDER_Z_BOT = 1.630 * SCALE_FACTOR + SHIFT_COG.z           # ~ +0.408 m
RUDDER_Z_TOP = 2.740 * SCALE_FACTOR + SHIFT_COG.z           # ~ +1.520 m
RUDDER_HINGE_Y = -3.165 * SCALE_FACTOR + SHIFT_COG.y        # ~ -5.0933 m
RUDDER_RAKE_DEG = 0.0

# Hero pilot eye datum (Blender frame: +X stbd, +Y nose, +Z up)
PILOT_EYE_BLENDER = (0.000, -1.080, 0.765)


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


def rebuild_la7_rudder(
    fin_static: bpy.types.Object,
    fin_envelope: bpy.types.Object,
    col: bpy.types.Collection,
    mat: bpy.types.Material,
    z_bot: float = RUDDER_Z_BOT,
    z_top: float = RUDDER_Z_TOP,
    hinge_y_bot: float = RUDDER_HINGE_Y,
    rake_deg: float = RUDDER_RAKE_DEG,
    gap: float = 0.006,
    n_span: int = 16,
    n_chord: int = 8,
) -> tuple[bpy.types.Object, bpy.types.Object, Vector, Vector]:
    """Rebuild the Lavochkin La-7 Rudder around a straight circular-nose vertical sternpost."""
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
        y = y_start - 1.25
        hit_y = None
        while y <= y_start:
            if x_width(y, z) is not None:
                hit_y = y
                break
            y += 0.005
        if hit_y is None:
            return y_start - 0.14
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

    raw_te = []
    for z in stations:
        yc = axis_y(z)
        y_te = trailing_y(z, yc + 0.02)
        if y_te > yc - 0.08:
            y_te = yc - 0.08
        raw_te.append(y_te)

    # Smooth convex trailing-edge envelope
    pts_2d = [(stations[i], -raw_te[i]) for i in range(len(stations))]
    hull: list[tuple[float, float]] = []
    for pt in pts_2d:
        while len(hull) >= 2:
            x1, y1 = hull[-2]
            x2, y2 = hull[-1]
            x3, y3 = pt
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
        xw = x_width(yc, z) or (-0.020, 0.020)
        xc = 0.5 * (xw[0] + xw[1])
        r = max(0.011, 0.5 * (xw[1] - xw[0]) * 0.92)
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

    z_cap = stations[-1] + 0.014
    yc_top = axis_y(stations[-1])
    y_te_top = te_map[stations[-1]]
    cap_ring = [
        (px * 0.35, 0.5 * (yc_top + y_te_top) + (py - 0.5 * (yc_top + y_te_top)) * 0.70, z_cap)
        for px, py, _ in rings[-1]
    ]
    rings.append(cap_ring)

    rudder_obj = loft("Rudder", rings, col, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)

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
        wc = x_width(yc_, z) or (-0.020, 0.020)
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


def carve_la7_wheel_wells(
    wing_obj: bpy.types.Object,
    mats: dict[str, bpy.types.Material],
    col: bpy.types.Collection,
) -> list[bpy.types.Object]:
    """Carve recessed Soviet A-14 steel-grey circular main wheel bays & leg troughs into inner wings."""
    bvh = make_bvh([wing_obj])
    well_parts: list[bpy.types.Object] = []
    # La-7 main wheels retract INWARD into center-wing circular bays centered at |x|=0.76, y=+0.56
    wy_c = 0.560
    wx_bay = 0.760
    rad_cut = 0.305

    def _wing_z(x: float, y: float) -> tuple[float, float]:
        h_lo = bvh.ray_cast(Vector((x, y, -2.0)), Vector((0.0, 0.0, 1.0)), 4.0)[0]
        h_hi = bvh.ray_cast(Vector((x, y, 2.0)), Vector((0.0, 0.0, -1.0)), 4.0)[0]
        return (h_lo.z if h_lo else -0.58, h_hi.z if h_hi else -0.22)

    def _in_well(x: float, y: float, pad: float = 0.0) -> bool:
        ax = abs(x)
        if math.hypot(ax - wx_bay, y - wy_c) < (rad_cut + pad):
            return True
        if (wx_bay + 0.16 - pad) < ax < (1.46 + pad) and abs(y - wy_c) < (0.095 + pad):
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
        bay_roof_z = min(zhi_c - 0.045, zlo_c + 0.15)
        n_seg = 24
        liner_verts, liner_faces, roof_verts = [], [], []
        for i in range(n_seg):
            ang = math.tau * i / n_seg
            px = cx + rad * math.cos(ang)
            py = cy + rad * math.sin(ang)
            zlo, zhi = _wing_z(px, py)
            z_bot = zlo - 0.002
            z_top = min(zhi - 0.045, max(z_bot + 0.04, zlo + 0.15))
            liner_verts.append((px, py, z_bot))
            liner_verts.append((px, py, z_top))
            roof_verts.append((px, py, z_top))
        for i in range(n_seg):
            ni = (i + 1) % n_seg
            ang_mid = math.tau * (i + 0.5) / n_seg
            px_m = cx + rad * math.cos(ang_mid)
            py_m = cy + rad * math.sin(ang_mid)
            in_gap = (
                (sign > 0 and px_m > cx + 0.14 and abs(py_m - wy_c) < 0.10)
                or (sign < 0 and px_m < cx - 0.14 and abs(py_m - wy_c) < 0.10)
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

        # Leg trough extending outboard to strut hinge |x|=1.46
        corners = [(sign * 0.92, wy_c - 0.095), (sign * 1.46, wy_c - 0.095), (sign * 1.46, wy_c + 0.095), (sign * 0.92, wy_c + 0.095)]
        if sign < 0:
            corners = list(reversed(corners))
        tb_v, tt_v = [], []
        for px, py in corners:
            zlo, zhi = _wing_z(px, py)
            tb_v.append((px, py, zlo - 0.002))
            tt_v.append((px, py, min(zhi - 0.045, max(zlo + 0.035, zlo + 0.13))))
        t_verts = tb_v + tt_v
        t_faces = [(7, 6, 5, 4), (0, 4, 5, 1), (2, 6, 7, 3)]
        t_faces.append((1, 5, 6, 2) if sign > 0 else (3, 7, 4, 0))
        well_parts.append(mesh_object(f"WheelWellTrough_{sfx}", t_verts, t_faces, col, mats["wheel_well"], smooth=False))
    return well_parts


def build_ash82fn_radial_and_cowl_details(
    mats: dict[str, bpy.types.Material],
    col: bpy.types.Collection,
) -> list[bpy.types.Object]:
    """Build static Shvetsov ASh-82FN 14-cyl twin-row radial, front shutters, side cowl gills & cooler cores."""
    parts: list[bpy.types.Object] = []

    # 1. Shvetsov ASh-82FN 14-cylinder twin-row radial engine cleanly recessed behind front cowl opening (Y=+2.15)
    parts.append(cylinder("ASh82Crankcase", (0.0, 2.02, 0.0), 0.21, 0.34, col, mats["engine_grey"], axis=(0.0, 1.0, 0.0), vertices=18))
    parts.append(cylinder("ASh82RearBaffle", (0.0, 1.66, 0.0), 0.50, 0.03, col, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=24))
    ring_pts = [(0.24 * math.cos(math.tau * i / 20), 2.13, 0.24 * math.sin(math.tau * i / 20)) for i in range(21)]
    parts.append(tube_from_points("ASh82IgnitionRing", ring_pts, 0.009, col, mats["hydraulic_brass"], resolution=1))

    # Front row (7 cylinders) + rear staggered row (7 cylinders), all strictly inside cowl opening R <= 0.48 m
    for row_idx, (y_row, phase_deg) in enumerate(((2.06, 0.0), (1.86, 360.0 / 14.0))):
        for k in range(7):
            ang = math.radians(phase_deg + k * (360.0 / 7.0))
            dx, dz = math.cos(ang), math.sin(ang)
            p_base = (0.18 * dx, y_row, 0.18 * dz)
            p_head = (0.43 * dx, y_row, 0.43 * dz)
            p_rock = (0.46 * dx, y_row, 0.46 * dz)
            parts.append(cylinder_between(f"ASh82Cyl_{row_idx}_{k}", p_base, p_head, 0.056, col, mats["engine_iron"], vertices=10))
            parts.append(cylinder_between(f"ASh82Head_{row_idx}_{k}", p_head, p_rock, 0.048, col, mats["engine_grey"], vertices=10))
            if row_idx == 0:
                for off_a in (-0.08, 0.08):
                    px, pz = math.cos(ang + off_a), math.sin(ang + off_a)
                    parts.append(cylinder_between(
                        f"ASh82Pushrod_{k}_{off_a:+.2f}",
                        (0.20 * px, y_row + 0.045, 0.20 * pz),
                        (0.42 * px, y_row + 0.038, 0.42 * pz),
                        0.0065, col, mats["metal_strut"], vertices=6,
                    ))

    # 2. Front radial cooling shutter ring (24 slats tucked inside front cowl throat at Y = +2.16)
    for k in range(24):
        ang = math.tau * k / 24.0
        r_mid = 0.36
        cx, cz = r_mid * math.cos(ang), r_mid * math.sin(ang)
        parts.append(box(
            f"CowlShutter_{k:02d}",
            (cx, 2.165, cz),
            (0.020, 0.016, 0.20),
            col, mats["dark"],
            rotation=(0.0, ang, math.radians(22.0)),
        ))

    # 3. Symmetric La-7 Side Cowl Cooling Gills (4 hinged louvers per side along rear cowl rim at Y = +0.78..+0.92)
    #    Rotated cleanly around Blender Y (radial tangents) + small outward flare, backed by dark plenum!
    for side in (-1.0, 1.0):
        parts.append(box(
            f"CowlGillPlenum_{side:+.0f}",
            (side * 0.598, 0.84, 0.02),
            (0.038, 0.20, 0.50),
            col, mats["exhaust_bore"],
        ))
        for gi, z_g in enumerate((-0.18, -0.05, 0.08, 0.21)):
            r_hull = math.sqrt(max(0.12, 0.628 ** 2 - z_g ** 2))
            roll_y = math.atan2(z_g, side * r_hull) if side > 0 else math.atan2(-z_g, r_hull)
            parts.append(box(
                f"CowlGill_{side:+.0f}_{gi}",
                (side * (r_hull + 0.004), 0.84, z_g),
                (0.012, 0.165, 0.112),
                col, mats["cowl_gill"],
                rotation=(0.0, -roll_y * 0.35, math.radians(-side * 8.0)),
            ))

    # 4. Wing-root leading-edge intake honeycomb cores (port carburettor intake & stbd vent at |x|=0.80, y=+0.82)
    for side, sfx in ((-1.0, "L"), (1.0, "R")):
        parts.append(box(
            f"WingRootIntakeCore_{sfx}",
            (side * 0.802, 0.840, -0.348),
            (0.225, 0.060, 0.068),
            col, mats["rad_core"],
        ))
        # Subtle vertical intake splitter vane inside port carburettor intake
        parts.append(box(
            f"WingRootIntakeVane_{sfx}",
            (side * 0.802, 0.858, -0.348),
            (0.008, 0.055, 0.064),
            col, mats["metal_strut"],
        ))

    # 5. Aft mid-fuselage belly oil cooler honeycomb matrix & guide vanes (Y = -1.29, Z = -0.725)
    parts.append(box("BellyOilCoolerCore", (0.0, -1.295, -0.725), (0.315, 0.075, 0.105), col, mats["rad_core"]))
    for zv in (-0.752, -0.725, -0.698):
        parts.append(box(f"BellyCoolerVane_{zv:.3f}", (0.0, -1.268, zv), (0.305, 0.060, 0.007), col, mats["metal_strut"]))

    # 6. 2x 20 mm ShVAK synchronized upper-nose cannon barrels, bores & recessed blast troughs
    #    Positioned cleanly on the smooth upper nose cowling at X = +-0.130, Y = +2.10..+2.305, Z = +0.432
    for side, sfx in ((-1.0, "L"), (1.0, "R")):
        gx = side * 0.130
        parts.append(cylinder_between(f"ShvakBarrel_{sfx}", (gx, 1.98, 0.436), (gx, 2.305, 0.431), 0.017, col, mats["gun_metal"], vertices=14))
        parts.append(cylinder_between(f"ShvakBore_{sfx}", (gx, 2.290, 0.431), (gx, 2.308, 0.431), 0.010, col, mats["exhaust_bore"], vertices=10))
        parts.append(box(
            f"ShvakTrough_{sfx}",
            (gx, 2.04, 0.438),
            (0.046, 0.44, 0.018),
            col, mats["dark"],
            rotation=(math.radians(-4.5), 0.0, 0.0),
        ))

    for p in parts:
        ensure_box_uvs(p)
    return parts


def build_exterior_cockpit_legacy(
    mats: dict[str, bpy.types.Material],
    col: bpy.types.Collection,
) -> bpy.types.Object:
    """Exterior La-7 cockpit tub, seat, rear armoured glass, PBP-1A sight & seated 1945 VVS pilot."""
    # Strictly inside canopy cutout (y in [-1.92, -0.35], |x| <= 0.27, helmet crown z=0.845 < canopy 0.903)
    parts = [
        box("ExtCockpitFloor", (0.0, -1.08, -0.02), (0.48, 1.18, 0.035), col, mats["interior_a14"]),
        box("ExtCockpitWallL", (-0.25, -1.08, 0.25), (0.028, 1.16, 0.54), col, mats["interior_a14"]),
        box("ExtCockpitWallR", (0.25, -1.08, 0.25), (0.028, 1.16, 0.54), col, mats["interior_a14"]),
        box("ExtCockpitRear", (0.0, -1.62, 0.30), (0.48, 0.035, 0.62), col, mats["interior_a14"]),
        box("ExtCockpitFront", (0.0, -0.48, 0.26), (0.48, 0.035, 0.54), col, mats["interior_a14"]),
        box("ExtCoaming", (0.0, -0.48, 0.635), (0.44, 0.18, 0.045), col, mats["cockpit_dark"], rotation=(math.radians(-8.0), 0.0, 0.0)),
        box("ExtPanel", (0.0, -0.52, 0.47), (0.42, 0.035, 0.30), col, mats["cockpit_dark"], rotation=(math.radians(-6.0), 0.0, 0.0)),
        box("ExtSeatPan", (0.0, -1.24, 0.11), (0.35, 0.30, 0.045), col, mats["interior_a14"]),
        box("ExtSeatBack", (0.0, -1.40, 0.35), (0.35, 0.035, 0.42), col, mats["interior_a14"], rotation=(math.radians(10.0), 0.0, 0.0)),
        box("ExtSeatArmour", (0.0, -1.45, 0.44), (0.35, 0.022, 0.48), col, mats["cockpit_dark"]),
        box("ExtRearArmourGlass", (0.0, -1.47, 0.72), (0.24, 0.032, 0.18), col, mats["armour_glass"], rotation=(math.radians(-8.0), 0.0, 0.0)),
        box("ExtSightBase", (0.0, -0.54, 0.69), (0.075, 0.10, 0.055), col, mats["cockpit_dark"]),
        box("ExtSightGlass", (0.0, -0.58, 0.76), (0.080, 0.008, 0.072), col, mats["glass"], rotation=(math.radians(40.0), 0.0, 0.0)),
        cylinder_between("ExtStick", (0.0, -0.84, 0.02), (0.0, -0.88, 0.36), 0.017, col, mats["cockpit_dark"], vertices=10),
    ]
    # Seated 1945 VVS Fighter Pilot (helmet crown Z = 0.845 m safely below canopy crown 0.903 m)
    parts.append(tube_from_points("PilotTorso", [
        (0.0, -1.24, 0.18), (0.0, -1.26, 0.38), (0.0, -1.28, 0.56),
    ], 0.120, col, mats["pilot_suit"], resolution=1))
    parts.append(box("PilotShoulders", (0.0, -1.28, 0.54), (0.31, 0.13, 0.095), col, mats["pilot_suit"]))
    for s in (-1.0, 1.0):
        parts.append(box(f"PilotHarness_{s:+.0f}", (s * 0.074, -1.18, 0.42),
                         (0.028, 0.018, 0.26), col, mats["harness"], rotation=(math.radians(-8.0), 0.0, 0.0)))
        parts.append(cylinder_between(f"PilotThigh_{s:+.0f}", (s * 0.085, -1.20, 0.18),
                                      (s * 0.090, -0.94, 0.16), 0.052, col, mats["pilot_suit"], vertices=10))
        parts.append(cylinder_between(f"PilotShin_{s:+.0f}", (s * 0.090, -0.94, 0.16),
                                      (s * 0.090, -0.68, 0.06), 0.042, col, mats["pilot_suit"], vertices=10))
    parts.append(cylinder_between("PilotArmR_Up", (0.14, -1.26, 0.53), (0.12, -1.08, 0.38), 0.038, col, mats["pilot_suit"], vertices=10))
    parts.append(cylinder_between("PilotArmR_Lo", (0.12, -1.08, 0.38), (0.02, -0.88, 0.37), 0.032, col, mats["pilot_suit"], vertices=10))
    parts.append(cylinder("PilotGloveR", (0.01, -0.88, 0.37), 0.030, 0.055, col, mats["leather"], axis=(0.0, 1.0, 0.0), vertices=10))
    parts.append(cylinder_between("PilotArmL_Up", (-0.14, -1.26, 0.53), (-0.18, -1.08, 0.40), 0.038, col, mats["pilot_suit"], vertices=10))
    parts.append(cylinder_between("PilotArmL_Lo", (-0.18, -1.08, 0.40), (-0.19, -0.82, 0.44), 0.032, col, mats["pilot_suit"], vertices=10))
    parts.append(cylinder("PilotGloveL", (-0.19, -0.82, 0.44), 0.030, 0.055, col, mats["leather"], axis=(0.0, 1.0, 0.0), vertices=10))
    parts.append(cylinder("PilotScarf", (0.0, -1.27, 0.62), 0.068, 0.045, col, mats["pilot_scarf"], axis=(0.0, 0.0, 1.0), vertices=14))
    parts.append(cylinder("PilotNeck", (0.0, -1.26, 0.66), 0.046, 0.048, col, mats["pilot_skin"], axis=(0.0, 0.0, 1.0), vertices=12))
    head_rings = [
        [(rx * math.cos(a), -1.21 + ry * math.sin(a), hz) for a in (math.tau * i / 16 for i in range(16))]
        for hz, rx, ry in (
            (0.675, 0.064, 0.074), (0.718, 0.085, 0.096), (0.764, 0.088, 0.102),
            (0.808, 0.078, 0.092), (0.836, 0.048, 0.058), (0.848, 0.016, 0.020),
        )
    ]
    parts.append(loft("PilotHelmet", head_rings, col, mats["leather"], cap_start=True, cap_end=True, split_angle_deg=45.0))
    for s in (-1.0, 1.0):
        parts.append(cylinder(f"PilotGoggles_{s:+.0f}", (s * 0.028, -1.115, 0.780),
                              0.018, 0.020, col, mats["cockpit_dark"], axis=(0.0, 1.0, 0.0), vertices=12))
    out = join_objects(parts, "CanopyFrameLegacy", col)
    uv_unwrap_all([out])
    return out


def _custom_materials(mats: dict[str, bpy.types.Material]) -> None:
    for old_key in ("wheel_well", "metal_hub"):
        old_m = mats.get(old_key)
        if old_m is not None:
            bpy.data.materials.remove(old_m, do_unlink=True)
    mats["wheel_well"] = material("wheel_well", (0.14, 0.165, 0.175), roughness=0.68, metallic=0.16, double_sided=True)
    mats["rad_core"] = material("rad_core", (0.032, 0.032, 0.035), roughness=0.80, metallic=0.38)
    mats["engine_grey"] = material("engine_grey", (0.20, 0.22, 0.24), roughness=0.45, metallic=0.62)
    mats["engine_iron"] = material("engine_iron", (0.048, 0.050, 0.054), roughness=0.58, metallic=0.72)
    mats["hydraulic_brass"] = material("hydraulic_brass", (0.38, 0.22, 0.075), roughness=0.36, metallic=0.80)
    mats["cowl_gill"] = material("cowl_gill", (0.14, 0.165, 0.19), roughness=0.54, metallic=0.12)
    mats["metal_hub"] = material("metal_hub", (0.11, 0.19, 0.11), roughness=0.48, metallic=0.32)  # VVS green hubs
    mats["armour_glass"] = material("armour_glass", (0.16, 0.36, 0.28), roughness=0.06, metallic=0.04, alpha=0.26, double_sided=True)
    mats["interior_a14"] = material("interior_a14", (0.145, 0.165, 0.175), roughness=0.70, metallic=0.10)
    mats["leather"] = material("leather", (0.080, 0.036, 0.020), roughness=0.66, metallic=0.02)
    mats["harness"] = material("harness", (0.24, 0.21, 0.13), roughness=0.90, metallic=0.0)
    mats["pilot_suit"] = material("pilot_suit", (0.105, 0.115, 0.080), roughness=0.86, metallic=0.0)
    mats["pilot_skin"] = material("pilot_skin", (0.42, 0.27, 0.20), roughness=0.62, metallic=0.0)
    mats["pilot_scarf"] = material("pilot_scarf", (0.72, 0.70, 0.64), roughness=0.72, metallic=0.0)


def main() -> None:
    fast = os.environ.get("AIRCRAFT_FAST") == "1"
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=SRC_GLB)

    # Immediately strip ALL 9 third-party materials, 9 embedded textures, and source UVs!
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

    # Transform to Iron Skies Blender datum (+Y nose, +X starboard, +Z up, CoG at origin, thrust Z=0)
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

    mats = create_common_materials(TEX_DIR, "la7", load_airframe=False)
    _custom_materials(mats)

    # -----------------------------------------------------------------------
    # 1. Classify welded islands from 'Object_6' (paint_top) & 'Object_7' (paint_bottom)
    # -----------------------------------------------------------------------
    fuse_parts: list[bpy.types.Object] = []
    wing_parts: list[bpy.types.Object] = []
    stab_parts: list[bpy.types.Object] = []
    fin_rud_parts: list[bpy.types.Object] = []
    belly_cooler_parts: list[bpy.types.Object] = []
    dropped_asymmetric = 0

    for src_key in ("Object_6", "Object_7"):
        islands = separate_welded_islands(by_name[src_key], col_tmp, weld_dist=0.001, prefix=src_key)
        bpy.data.objects.remove(by_name[src_key], do_unlink=True)
        for o in islands:
            mn, mx = obj_bbox(o)
            c = (mn + mx) * 0.5
            # Drop asymmetric port-only raw cowl slab (x in [-0.68,-0.53], y in [+0.78,+1.04], z > -0.18)
            # We author crisp symmetric rear cowl cooling gills on BOTH sides!
            if mx.x < -0.50 and mn.x > -0.72 and mn.y > 0.72 and mx.y < 1.12 and mn.z > -0.20:
                bpy.data.objects.remove(o, do_unlink=True)
                dropped_asymmetric += 1
                continue
            # Mid-fuselage ventral oil cooler scoop & exit flap (|x| < 0.24, y in [-2.35,-1.18], z < -0.46)
            if abs(c.x) < 0.24 and mn.y > -2.35 and mx.y < -1.18 and mx.z < -0.46:
                belly_cooler_parts.append(o)
                continue
            # Horizontal tailplane + elevators + center root (y < -3.95, z > 0.30)
            if mx.y < -3.95 and mn.z > 0.30:
                stab_parts.append(o)
                continue
            # Main wings + raw ailerons + wingtips (|x| reaches > 0.85, y in [-2.00,+1.00])
            if (mx.x > 0.85 or mn.x < -0.85) and mn.y > -2.00 and mx.y < 1.00:
                wing_parts.append(o)
                continue
            # Fuselage top/bottom, cowl front lip ring, rear turtledeck fairing
            fuse_parts.append(o)

    # -----------------------------------------------------------------------
    # 2. Classify welded islands from 'Object_9' (paint_side: fuselage flanks, fin+rudder, cooler sides)
    # -----------------------------------------------------------------------
    s_islands = separate_welded_islands(by_name["Object_9"], col_tmp, weld_dist=0.001, prefix="Side")
    bpy.data.objects.remove(by_name["Object_9"], do_unlink=True)
    for o in s_islands:
        mn, mx = obj_bbox(o)
        c = (mn + mx) * 0.5
        # Drop asymmetric port-only raw cowl slab sides
        if mx.x < -0.50 and mn.x > -0.72 and mn.y > 0.72 and mx.y < 1.12 and mn.z > -0.20:
            bpy.data.objects.remove(o, do_unlink=True)
            dropped_asymmetric += 1
            continue
        # Mid-fuselage ventral oil cooler sides
        if abs(c.x) < 0.24 and mn.y > -2.35 and mx.y < -1.18 and mx.z < -0.46:
            belly_cooler_parts.append(o)
            continue
        # Vertical fin & rudder (y < -3.50, z > -0.02, |x| < 0.18)
        if mx.y < -3.50 and mn.z > -0.02 and mx.x < 0.18 and mn.x > -0.18:
            fin_rud_parts.append(o)
            continue
        fuse_parts.append(o)

    # -----------------------------------------------------------------------
    # 3. Canopy glass ('Object_11'): keep single-walled outer bubble, strip raw internal armour box
    # -----------------------------------------------------------------------
    cg_islands = separate_welded_islands(by_name["Object_11"], col_tmp, weld_dist=0.0005, prefix="Cg")
    bpy.data.objects.remove(by_name["Object_11"], do_unlink=True)
    outer_glass_obj = max(cg_islands, key=lambda o: len(o.data.polygons))
    for o in cg_islands:
        if o is not outer_glass_obj:
            bpy.data.objects.remove(o, do_unlink=True)

    bm_g = bmesh.new()
    bm_g.from_mesh(outer_glass_obj.data)
    bm_g.normal_update()
    for f in bm_g.faces:
        fc = f.calc_center_median()
        out_dir = Vector((fc.x, (fc.y + 1.10) * 0.22, fc.z - 0.42))
        if f.normal.dot(out_dir) < 0.0:
            f.normal_flip()
    bm_g.to_mesh(outer_glass_obj.data)
    bm_g.free()
    outer_glass_obj.data.update()
    set_smooth_shading(outer_glass_obj)
    decimate(outer_glass_obj, 0.65)

    # -----------------------------------------------------------------------
    # 4. Spinner ('Object_19') & Navigation Lights ('Object_13/15/17')
    # -----------------------------------------------------------------------
    spinner_obj = by_name["Object_19"]
    spinner_obj.name = "Spinner"
    spinner_obj.data.name = "Spinner"
    weld_and_orient(spinner_obj, dist=0.0015)

    nav_port_obj = by_name["Object_13"]
    nav_port_obj.name = "PortNavLens"
    nav_port_obj.data.name = "PortNavLens"
    nav_stbd_obj = by_name["Object_15"]
    nav_stbd_obj.name = "StbdNavLens"
    nav_stbd_obj.data.name = "StbdNavLens"
    nav_tail_obj = by_name["Object_17"]
    nav_tail_obj.name = "TailNavLight"
    nav_tail_obj.data.name = "TailNavLight"

    # -----------------------------------------------------------------------
    # 5. Strictly WHITELIST islands from 'Object_4' (strips 100% floating 3D decals & cockpit junk!)
    # -----------------------------------------------------------------------
    o4_islands = separate_welded_islands(by_name["Object_4"], col_tmp, weld_dist=0.0015, prefix="O4")
    bpy.data.objects.remove(by_name["Object_4"], do_unlink=True)

    prop_blades_parts: list[bpy.types.Object] = []
    tyre_l_parts, hub_l_parts, strut_l_parts, door_l_parts = [], [], [], []
    tyre_r_parts, hub_r_parts, strut_r_parts, door_r_parts = [], [], [], []
    tw_tyre_parts, tw_hub_parts, tw_fork_parts, tw_door_parts = [], [], [], []
    wing_intake_parts: list[bpy.types.Object] = []
    exhaust_port_parts: list[bpy.types.Object] = []
    cowl_ring_parts: list[bpy.types.Object] = []
    pitot_parts: list[bpy.types.Object] = []
    aerial_parts: list[bpy.types.Object] = []
    canopy_frame_parts: list[bpy.types.Object] = []
    discarded_decals_and_junk = 0

    for o in o4_islands:
        mn, mx = obj_bbox(o)
        c = (mn + mx) * 0.5
        d = mx - mn
        nf = len(o.data.polygons)

        # 5a. 3x VISh-105V Propeller blades (y in [+2.20, +2.45], nf > 2000)
        if mn.y > 2.18 and mx.y < 2.48 and nf > 1500:
            prop_blades_parts.append(o)
            continue

        # 5b. Cowl front/mid/rear circular baffle & reinforcement rings (centered x=0, y > +0.70, dia > 0.95 m)
        if abs(c.x) < 0.05 and mn.y > 0.70 and d.x > 0.95 and d.z > 0.95 and d.y < 0.08:
            cowl_ring_parts.append(o)
            continue

        # 5c. Main landing gear tyres, hubs, struts, axles, outer doors (|x| in [1.10, 1.60], y in [+0.20, +1.08], z < -0.40)
        if 1.10 < abs(c.x) < 1.60 and 0.20 < c.y < 1.08 and mx.z < -0.40:
            is_left = c.x < 0.0
            if 0.60 < d.y < 0.70 and 0.60 < d.z < 0.70 and nf > 1500:
                (tyre_l_parts if is_left else tyre_r_parts).append(o)
            elif 0.28 < d.y < 0.38 and 0.28 < d.z < 0.38 and nf > 200:
                (hub_l_parts if is_left else hub_r_parts).append(o)
            elif abs(c.x) > 1.44 and d.x < 0.06 and (d.z > 0.16 or d.y > 0.24):
                # Outer strut fairing doors & lower wheel cover doors -> GearDoorsL/R
                (door_l_parts if is_left else door_r_parts).append(o)
            else:
                # Struts, oleos, axles, diagonal retraction jacks (we mirror stbd -> port for 100% symmetry!)
                (strut_l_parts if is_left else strut_r_parts).append(o)
            continue

        # 5d. Tailwheel (tyre, hub, fork/axle, bay doors) (|x| < 0.15, y in [-4.90, -4.35], z in [-0.60, -0.10])
        if abs(c.x) < 0.15 and -4.90 < c.y < -4.35 and mx.z < -0.10:
            if 0.26 < d.y < 0.36 and 0.26 < d.z < 0.36 and nf > 1500:
                tw_tyre_parts.append(o)
            elif 0.12 < d.y < 0.21 and 0.12 < d.z < 0.21 and nf > 200:
                tw_hub_parts.append(o)
            elif abs(c.x) > 0.05 and d.x < 0.025 and d.y > 0.16:
                tw_door_parts.append(o)
            else:
                tw_fork_parts.append(o)
            continue

        # 5e. Signature La-7 wing-root leading-edge intakes (|x| in [0.64, 0.96], y in [+0.74, +0.94], z in [-0.42, -0.28])
        if 0.64 < abs(c.x) < 0.96 and 0.74 < c.y < 0.94 and -0.44 < c.z < -0.26:
            wing_intake_parts.append(o)
            continue

        # 5f. Lower-rear cowl exhaust outlet ports (|x| in [0.48, 0.60], y in [+0.45, +0.76], z in [-0.40, -0.24])
        if 0.48 < abs(c.x) < 0.60 and 0.45 < c.y < 0.76 and -0.40 < c.z < -0.24:
            exhaust_port_parts.append(o)
            continue

        # 5g. Starboard wing pitot tube + bracket (x > 3.95, y > +0.10)
        if c.x > 3.95 and c.y > 0.10:
            pitot_parts.append(o)
            continue

        # 5h. Dorsal aerial mast, fin antenna post, and antenna wire (|x| < 0.04, y in [-5.0, -2.1], z > +0.68)
        if abs(c.x) < 0.04 and -5.05 < c.y < -2.10 and mn.z > 0.68:
            aerial_parts.append(o)
            continue

        # 5i. Exterior canopy framing bows & side/upper rails (nf == 320, z > +0.40, y in [-2.05, -0.24])
        if nf == 320 and mn.z > 0.40 and mn.y > -2.05 and mx.y < -0.24 and abs(c.x) < 0.40:
            canopy_frame_parts.append(o)
            continue

        # Everything else (ALL floating 3D stars / numerals / raw 9-cyl blocks / raw cockpit junk / raw gun stubs) -> STRIP!
        bpy.data.objects.remove(o, do_unlink=True)
        discarded_decals_and_junk += 1

    print(
        f"[la7] classified: fuse={len(fuse_parts)} wing={len(wing_parts)} stab={len(stab_parts)} "
        f"fin_rud={len(fin_rud_parts)} belly_cooler={len(belly_cooler_parts)} prop={len(prop_blades_parts)} "
        f"intakes={len(wing_intake_parts)} exh={len(exhaust_port_parts)} cframe={len(canopy_frame_parts)} "
        f"aerial={len(aerial_parts)} dropped_asym={dropped_asymmetric} stripped_decals_junk={discarded_decals_and_junk}"
    )

    # -----------------------------------------------------------------------
    # 6. Assemble & weld Fuselage (Front / Center / Rear) + Belly Oil Cooler
    # -----------------------------------------------------------------------
    fuse_env = join_objects([duplicate_mesh(p, p.name + "_env", col_tmp) for p in fuse_parts], "FuseEnv", col_tmp)
    weld_and_orient(fuse_env, dist=0.002)

    fuse_all = join_objects(fuse_parts, "FuseAll", col_ext)
    weld_and_orient(fuse_all, dist=0.002)
    decimate(fuse_all, 0.28)

    # Ensure strictly outward fuselage normals
    bm_fo = bmesh.new()
    bm_fo.from_mesh(fuse_all.data)
    bm_fo.normal_update()
    for f in bm_fo.faces:
        fc = f.calc_center_median()
        radial = Vector((fc.x, 0.0, fc.z - 0.05))
        if radial.length > 0.05 and f.normal.dot(radial) < -0.22:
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

    belly_cooler = join_objects(belly_cooler_parts, "BellyOilCooler", col_ext)
    weld_and_orient(belly_cooler, dist=0.002)
    decimate(belly_cooler, 0.55)

    # -----------------------------------------------------------------------
    # 7. Assemble Vertical Fin & Exact Bisected Rudder
    # -----------------------------------------------------------------------
    fin_env = join_objects([duplicate_mesh(p, p.name + "_fenv", col_tmp) for p in fin_rud_parts], "FinEnv", col_tmp)
    weld_and_orient(fin_env, dist=0.002)
    fin_static = join_objects(fin_rud_parts, "Fin", col_ext)
    weld_and_orient(fin_static, dist=0.002)
    decimate(fin_static, 0.45)

    rudder_obj, fin_cove, rudder_axis, rudder_piv = rebuild_la7_rudder(
        fin_static, fin_env, col_ext, mats["airframe"],
    )
    fin_obj = join_objects([fin_static, fin_cove], "Fin", col_ext)

    # Attach tail nav light cleanly to Rudder (rides on rudder trailing edge)
    apply_material(nav_tail_obj, mats["tail_lens"])
    ensure_box_uvs(nav_tail_obj)
    repivot_and_parent(nav_tail_obj, obj_center(nav_tail_obj), rudder_obj)

    # -----------------------------------------------------------------------
    # 8. Assemble Wings + Exact Bisected AileronL/R & Split FlapL/R + Carved Wheel Wells
    # -----------------------------------------------------------------------
    # Drop raw internal X-rib partitions at x = 0, 3.085, 4.708
    rib_xs = (0.0, 3.085, 4.708)
    wing_env = join_objects([duplicate_mesh(p, p.name + "_wenv", col_tmp) for p in wing_parts], "WingEnv", col_tmp)
    weld_and_orient(wing_env, dist=0.0025, drop_internal_x_ribs=rib_xs)

    wing_all = join_objects(wing_parts, "WingAll", col_ext)
    weld_and_orient(wing_all, dist=0.0025, drop_internal_x_ribs=rib_xs)
    decimate(wing_all, 0.42)

    wing_r, wing_l = bisect_split(wing_all, "WingR", "WingL", (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), col_ext)
    bpy.data.objects.remove(wing_all, do_unlink=True)

    # Ailerons: |x| = 3.12..4.64 m (exact La-7 aileron span inboard of rounded fixed wingtips)
    ail_hy_root_l, ail_hy_tip_l = chord_fraction_hinge([wing_env], -1.0, 3.12, 4.64, 0.74, y_probe=-0.10)
    ail_hy_root_r, ail_hy_tip_r = chord_fraction_hinge([wing_env], +1.0, 3.12, 4.64, 0.74, y_probe=-0.10)
    ail_hy_root = 0.5 * (ail_hy_root_l + ail_hy_root_r)
    ail_hy_tip = 0.5 * (ail_hy_tip_l + ail_hy_tip_r)
    surf_ail_l = rebuild_trailing_surface(
        "AileronL", -1.0, 3.12, 4.64, ail_hy_root, ail_hy_tip,
        [wing_l], [wing_env], col_ext, mats["airframe"],
        gap=0.006, end_gap=0.010, n_span=14, n_chord=8, te_fit_degree=None,
    )
    surf_ail_r = rebuild_trailing_surface(
        "AileronR", +1.0, 3.12, 4.64, ail_hy_root, ail_hy_tip,
        [wing_r], [wing_env], col_ext, mats["airframe"],
        gap=0.006, end_gap=0.010, n_span=14, n_chord=8, te_fit_degree=None,
    )

    # Split landing flaps: |x| = 0.65..3.05 m (wing-root fillet to aileron root)
    flp_hy_root_l, flp_hy_tip_l = chord_fraction_hinge([wing_env], -1.0, 0.65, 3.05, 0.80, y_probe=-0.25)
    flp_hy_root_r, flp_hy_tip_r = chord_fraction_hinge([wing_env], +1.0, 0.65, 3.05, 0.80, y_probe=-0.25)
    flp_hy_root = 0.5 * (flp_hy_root_l + flp_hy_root_r)
    flp_hy_tip = 0.5 * (flp_hy_tip_l + flp_hy_tip_r)
    surf_flp_l = rebuild_trailing_surface(
        "FlapL", -1.0, 0.65, 3.05, flp_hy_root, flp_hy_tip,
        [wing_l], [wing_env], col_ext, mats["airframe"],
        gap=0.006, end_gap=0.010, n_span=16, n_chord=8, te_fit_degree=None,
    )
    surf_flp_r = rebuild_trailing_surface(
        "FlapR", +1.0, 0.65, 3.05, flp_hy_root, flp_hy_tip,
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
    well_hw_parts = carve_la7_wheel_wells(wing_main, mats, col_ext)

    # Join wing-root leading-edge intake cowlings into WingMain (tag 1 so camo wraps seamlessly!)
    if wing_intake_parts:
        intakes_obj = join_objects(wing_intake_parts, "WingRootIntakes", col_ext)
        weld_and_orient(intakes_obj, dist=0.002)
        wing_main = join_objects([wing_main, intakes_obj], "WingMain", col_ext)

    # -----------------------------------------------------------------------
    # 9. Horizontal Tailplane + Exact Bisected ElevatorL/R
    # -----------------------------------------------------------------------
    tail_ribs = (0.0, 0.20, 1.547)
    tail_env = join_objects([duplicate_mesh(p, p.name + "_tenv", col_tmp) for p in stab_parts], "TailEnv", col_tmp)
    weld_and_orient(tail_env, dist=0.002, drop_internal_x_ribs=tail_ribs)

    stab_all = join_objects(stab_parts, "TailplaneAll", col_ext)
    weld_and_orient(stab_all, dist=0.002, drop_internal_x_ribs=tail_ribs)
    decimate(stab_all, 0.40)

    stab_r, stab_l = bisect_split(stab_all, "StabR", "StabL", (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), col_ext)
    bpy.data.objects.remove(stab_all, do_unlink=True)

    el_hy_root_l, el_hy_tip_l = chord_fraction_hinge([tail_env], -1.0, 0.24, 1.50, 0.62, y_probe=-4.75)
    el_hy_root_r, el_hy_tip_r = chord_fraction_hinge([tail_env], +1.0, 0.24, 1.50, 0.62, y_probe=-4.75)
    el_hy_root = 0.5 * (el_hy_root_l + el_hy_root_r)
    el_hy_tip = 0.5 * (el_hy_tip_l + el_hy_tip_r)
    surf_el_l = rebuild_trailing_surface(
        "ElevatorL", -1.0, 0.24, 1.50, el_hy_root, el_hy_tip,
        [stab_l], [tail_env], col_ext, mats["airframe"],
        gap=0.005, end_gap=0.008, n_span=14, n_chord=8, te_fit_degree=None,
    )
    surf_el_r = rebuild_trailing_surface(
        "ElevatorR", +1.0, 0.24, 1.50, el_hy_root, el_hy_tip,
        [stab_r], [tail_env], col_ext, mats["airframe"],
        gap=0.005, end_gap=0.008, n_span=14, n_chord=8, te_fit_degree=None,
    )
    tuck_cove_inside_skin(surf_el_l.cove, stab_l, inset=0.006)
    tuck_cove_inside_skin(surf_el_r.cove, stab_r, inset=0.006)
    stab_obj = join_objects([stab_l, stab_r, surf_el_l.cove, surf_el_r.cove], "Tailplane", col_ext)

    ail_l, ail_r = surf_ail_l.obj, surf_ail_r.obj
    flp_l, flp_r = surf_flp_l.obj, surf_flp_r.obj
    elev_l, elev_r = surf_el_l.obj, surf_el_r.obj

    for surf_o in (ail_l, ail_r, flp_l, flp_r, elev_l, elev_r):
        bpy.ops.object.select_all(action="DESELECT")
        surf_o.select_set(True)
        bpy.context.view_layer.objects.active = surf_o
        for mod in list(surf_o.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)

    tw_doors = join_objects(tw_door_parts, "TailWheelDoors", col_ext)

    for env_o in (fuse_env, fin_env, wing_env, tail_env):
        bpy.data.objects.remove(env_o, do_unlink=True)

    # -----------------------------------------------------------------------
    # 10. Split Canopy Glass & Frame into Windscreen / Sliding CanopyHood / Fixed Rear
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
    hood_frame_mesh, rear_frame_mesh = bisect_split(
        cf_aft_tmp, "CanopyHoodFrame", "RearCanopyFrame", (0.0, CANOPY_HOOD_AFT_Y, 0.0), (0.0, 1.0, 0.0), col_ext
    )
    bpy.data.objects.remove(cframe_all, do_unlink=True)
    bpy.data.objects.remove(cf_aft_tmp, do_unlink=True)

    # -----------------------------------------------------------------------
    # 11. Propeller (Spinner + 3-blade VISh-105V scaled radially to exact 3.10 m diameter)
    # -----------------------------------------------------------------------
    prop_blades = join_objects(prop_blades_parts, "PropellerBlades", col_ext)
    prop_hub = Vector((0.0, obj_center(prop_blades).y, 0.0))
    weld_and_orient(prop_blades, dist=0.002)
    bm_pb = bmesh.new()
    bm_pb.from_mesh(prop_blades.data)
    bm_pb.normal_update()
    drop_pb = []
    for f in bm_pb.faces:
        fc = f.calc_center_median()
        rad = Vector((fc.x - prop_hub.x, 0.0, fc.z - prop_hub.z))
        r_len = rad.length
        if 0.45 < r_len < 1.48 and abs(f.normal.dot(rad / r_len)) > 0.85:
            drop_pb.append(f)
    if drop_pb:
        bmesh.ops.delete(bm_pb, geom=drop_pb, context="FACES")
    bmesh.ops.recalc_face_normals(bm_pb, faces=bm_pb.faces)
    bm_pb.to_mesh(prop_blades.data)
    bm_pb.free()
    prop_blades.data.update()
    decimate(prop_blades, 0.56)

    # Scale blades radially in (X, Z) around prop_hub to exact R = 1.550 m (3.10 m VISh-105V)
    cur_r = max(math.hypot(v.co.x - prop_hub.x, v.co.z - prop_hub.z) for v in prop_blades.data.vertices)
    if cur_r > 0.5:
        r_scale = PROP_RADIUS / cur_r
        for v in prop_blades.data.vertices:
            v.co.x = prop_hub.x + (v.co.x - prop_hub.x) * r_scale
            v.co.z = prop_hub.z + (v.co.z - prop_hub.z) * r_scale
        prop_blades.data.update()

    # -----------------------------------------------------------------------
    # 12. Landing Gear (100% symmetric L/R by mirroring starboard onto port; raise outer wheel cover clear of ground!)
    # -----------------------------------------------------------------------
    tyre_l = join_objects(tyre_l_parts, "TyreMeshL", col_ext)
    tyre_r = join_objects(tyre_r_parts, "TyreMeshR", col_ext)
    hub_l = join_objects(hub_l_parts, "HubMeshL", col_ext)
    hub_r = join_objects(hub_r_parts, "HubMeshR", col_ext)

    mn_tr, _ = obj_bbox(tyre_r)
    tyre_bot_z = mn_tr.z  # ~ -1.841 m

    # Raise/scale lower wheel cover door so its lowest vertex stays >= 8.5 cm ABOVE tyre contact patch!
    for o in door_r_parts:
        dmn, dmx = obj_bbox(o)
        if dmn.z < tyre_bot_z + 0.085:
            z_top = dmx.z
            z_target_bot = tyre_bot_z + 0.090
            old_h = max(0.05, z_top - dmn.z)
            new_h = max(0.05, z_top - z_target_bot)
            sz_scale = new_h / old_h
            for v in o.data.vertices:
                v.co.z = z_top - (z_top - v.co.z) * sz_scale
            o.data.update()

    door_r = join_objects(door_r_parts, "GearDoorsR", col_ext)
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

    for m, r in ((tyre_l, 0.24), (tyre_r, 0.24), (tw_tyre, 0.24)):
        decimate(m, r)

    # -----------------------------------------------------------------------
    # 13. Static Hardware (ASh-82FN 14-cyl radial, cowl shutters, gills, exhausts, 2x ShVAK, pitot, aerial, nav)
    # -----------------------------------------------------------------------
    hw_extra = build_ash82fn_radial_and_cowl_details(mats, col_ext)
    exh_ports = join_objects(exhaust_port_parts, "ExhaustPorts", col_ext)
    cowl_rings = join_objects(cowl_ring_parts, "CowlRings", col_ext)
    pitot_obj = join_objects(pitot_parts, "PitotTube", col_ext)
    aerial_obj = join_objects(aerial_parts, "AerialMastAndWire", col_ext)

    apply_material(exh_ports, mats["hot_steel"])
    apply_material(cowl_rings, mats["dark"])
    apply_material(pitot_obj, mats["metal_strut"])
    apply_material(aerial_obj, mats["dark"])
    apply_material(nav_port_obj, mats["port_lens"])
    apply_material(nav_stbd_obj, mats["starboard_lens"])

    for p in (exh_ports, cowl_rings, pitot_obj, aerial_obj, nav_port_obj, nav_stbd_obj, *well_hw_parts):
        ensure_box_uvs(p)

    join_objects(
        [exh_ports, cowl_rings, pitot_obj, aerial_obj, nav_port_obj, nav_stbd_obj, *hw_extra, *well_hw_parts],
        "ExteriorHardware", col_ext,
    )

    # -----------------------------------------------------------------------
    # 14. Tag Painted Airframe Meshes, Pack Unified 4K UVMap, Bake & Synthesize PBR Skin!
    # -----------------------------------------------------------------------
    # Part tags:
    #   0 = Fuselage (metal forward radial cowl y > +0.62, plywood aft)
    #   1 = Main wings + wing-root intakes + wing coves
    #   2 = Fabric-covered control surfaces (ailerons, elevators, rudder)
    #   3 = Spinner cone
    #   4 = Canopy framing (windscreen, sliding hood, fixed rear)
    #   5 = Horizontal tailplane
    #   6 = Underside belly oil cooler, main/tail gear doors (AMT-7)
    #   7 = Vertical fin
    #   8 = Split landing flaps (FlapL/R)
    set_tag_attribute(wing_main, 1)
    set_tag_attribute(stab_obj, 5)
    set_tag_attribute(belly_cooler, 6)
    set_tag_attribute(tw_doors, 6)
    ext_static = join_objects([wing_main, stab_obj, belly_cooler, tw_doors], "ExteriorStatic", col_ext)

    for o, t in (
        (f_front, 0), (f_center, 0), (f_rear, 0),
        (ail_l, 2), (ail_r, 2), (elev_l, 2), (elev_r, 2), (rudder_obj, 2),
        (flp_l, 8), (flp_r, 8),
        (spinner_obj, 3),
        (ws_frame_mesh, 4), (hood_frame_mesh, 4), (rear_frame_mesh, 4),
        (door_l, 6), (door_r, 6),
        (fin_obj, 7),
    ):
        set_tag_attribute(o, t)

    painted = [
        f_front, f_center, f_rear, ext_static, fin_obj,
        ail_l, ail_r, flp_l, flp_r, elev_l, elev_r, rudder_obj,
        spinner_obj, ws_frame_mesh, hood_frame_mesh, rear_frame_mesh,
        door_l, door_r,
    ]
    if not fast:
        pack_shared_uv_atlas(painted, margin=0.0022)
        bake_buffers_and_ao(painted, CACHE_DIR, TEX_DIR, "la7", size=4096, ao_size=1024, ao_samples=24)
        subprocess.check_call(["python3", SKIN_SCRIPT, CACHE_DIR, TEX_DIR])
        mats = create_common_materials(TEX_DIR, "la7", load_airframe=True)
        _custom_materials(mats)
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
    # 15. Build Contract Node Hierarchies (Propeller, CanopyHood, Gear, CockpitInterior)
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
        top_piv = Vector((wh_piv.x, wh_piv.y, -0.42))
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
    tw_top = Vector((0.0, tw_piv.y + 0.08, -0.18))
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
    ci_root = empty_node("CockpitInterior", (0.0, -1.08, 0.42), col_cock)
    empty_node("CockpitStatic", (0.0, -1.08, 0.42), col_cock, parent=ci_root)
    legacy_pilot = build_exterior_cockpit_legacy(mats, col_ext)
    legacy_pilot.parent = None
    add_fallback_floor(col_cock, mats, center=(0.0, -1.08, -0.04), size=(0.48, 1.10, 0.03))
    add_needle_stubs(col_cock, mats, origin=(0.0, -0.52, 0.48))
    empty_node("DamageSmokeAnchor", (0.0, 1.55, 0.08), col_ext)

    for o in list(col_tmp.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(col_tmp)

    # Consolidate: triangulate n-gons, ensure unified UVMap & clean root transforms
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
            if not o.data.uv_layers:
                ensure_box_uvs(o)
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
        "Propeller": {"hub_B": [round(v, 4) for v in prop_hub]},
        "wheels": wheel_report,
        "gun_muzzles_body": {
            "shvak_L": [2.305, -0.130, -0.431],
            "shvak_R": [2.305, +0.130, -0.431],
        },
        "canopy_seams": {
            "ws_bow_y": round(CANOPY_WS_BOW_Y, 4),
            "hood_aft_y": round(CANOPY_HOOD_AFT_Y, 4),
            "fuse_cut_fwd_y": FUSE_CUT_FWD_Y,
            "fuse_cut_aft_y": FUSE_CUT_AFT_Y,
        },
    }
    print("[la7] KINEMATICS=" + json.dumps(kinematics_summary))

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
    d_all = mx_all - mn_all
    print(f"[la7] FINAL BBOX: span={d_all.x:.4f} m, len={d_all.y:.4f} m, h={d_all.z:.4f} m, tris={tris:,}")
    print(f"[la7] BBOX min={tuple(round(v, 4) for v in mn_all)} max={tuple(round(v, 4) for v in mx_all)}")


if __name__ == "__main__":
    main()
