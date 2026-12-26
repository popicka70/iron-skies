"""Build the Vickers Wellington B Mk X exterior from CC0 vickers_wellington_b.x.glb.

Adapts `art/reference-models/wellington-bx-mgg8/source/vickers_wellington_b.x.glb`
into the Iron Skies frame (+Y nose, +X starboard, +Z up, 26.26 m span), pitches
nose-down -8.0 deg from museum taildragger stance to level cruise waterline,
decimates cleanly to ~42k tris LOD0, separates twin Hercules propellers
(`PropellerL`/`PropellerR`), rebuilds exact hinged trailing-edge control surfaces
(`AileronL/R`, `FlapL/R`, `ElevatorL/R`) via `hinged_surface.rebuild_trailing_surface`
and the `+4.17 deg` raked tall `Rudder` via exact plane bisection + sealed fin cove,
separates circular concentric main/tail tyres from static forks/struts, populates
`WindscreenFrame` and `CanopyHoodFrame` while clearing low-poly source interior junk,
tags sheet-metal Bristol Hercules cowlings/nacelles separately from fabric-covered
geodetic surfaces, bakes UV buffers + AO, synthesizes RAF Bomber Command Night Scheme
PBR textures (`HE239` / `NA-Y`), and exports `wellington-bx_lod0.glb`.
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
from aircraft_common import loft  # noqa: E402
from skin_closure import close_skin  # noqa: E402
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
SRC_GLB = os.path.join(ROOT, "art/reference-models/wellington-bx-mgg8/source/vickers_wellington_b.x.glb")
OUT_GLB = os.path.join(ROOT, "game/assets/aircraft/wellington-bx/model/wellington-bx_lod0.glb")
OUT_BLEND = os.path.join(ROOT, "art/aircraft/wellington-bx/wellington-bx.blend")
TEX_DIR = os.path.join(ROOT, "game/assets/aircraft/wellington-bx/model/textures")
CACHE_DIR = os.path.expanduser("~/.cache/iron-skies/agy-wellington-bx/skin_bake")
SKIN_SCRIPT = os.path.join(ROOT, "tools/blender/build_wellington_bx_skin.py")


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


def weld_and_orient(o: bpy.types.Object, dist: float = 0.0025, remove_internal_x_ribs: bool = False) -> None:
    """Weld split source vertices and orient face normals consistently outward before decimation."""
    if o is None or o.type != "MESH" or len(o.data.polygons) == 0:
        return
    bm = bmesh.new()
    bm.from_mesh(o.data)
    if remove_internal_x_ribs:
        # Source wing/tailplane shells contain internal span-station bulkhead ribs at fixed |x|
        # (|x| in {0.92, 2.15, 3.72, 7.70}) that create non-manifold T-junctions and culled patches.
        rib_xs = (0.92, 2.15, 3.72, 7.701)
        bm.normal_update()
        drop_ribs = [
            f for f in bm.faces
            if abs(f.normal.x) > 0.94
            and min(abs(abs(f.calc_center_median().x) - rx) for rx in rib_xs) < 0.04
        ]
        if drop_ribs:
            bmesh.ops.delete(bm, geom=drop_ribs, context="FACES")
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


def build_closed_belly_panel(
    fuse_env: bpy.types.Object,
    col: bpy.types.Collection,
    mat: bpy.types.Material,
) -> bpy.types.Object:
    """Build a closed, flush geodetic-textured bomb-bay belly skin sealing the 1.20 m x 8.74 m
    open belly cutout (`y in [-2.42, +6.38]`) directly against the measured fuselage keel edges.

    Subdivided cleanly (~0.25 m pitch, exact stations at y = -2.40, 1.50, 2.40, 5.10, 6.36)
    so `AircraftVisual.BombBay.cs` cuts a crisp rectangular aperture when the doors open.
    """
    mw = fuse_env.matrix_world
    pts = [mw @ v.co for v in fuse_env.data.vertices]

    y_stations = sorted({
        round(-2.44 + i * (6.40 - (-2.44)) / 36.0, 3) for i in range(37)
    } | {-2.44, -2.40, -1.50, 0.00, 1.50, 2.40, 5.10, 6.36, 6.40})

    def sample_keel_edge(y_s: float) -> tuple[float, float]:
        band = [
            p for p in pts
            if abs(p.y - y_s) <= 0.30 and 0.45 <= abs(p.x) <= 0.78 and p.z < -1.48
        ]
        if not band:
            return 0.60, -1.74
        band.sort(key=lambda p: abs(p.x))
        inner = band[:max(4, len(band) // 5)]
        x_e = sum(abs(p.x) for p in inner) / len(inner)
        z_e = min(p.z for p in inner)
        return max(0.575, min(0.645, x_e + 0.012)), z_e + 0.003

    u_cols = [-1.0, -0.75, -0.50, -0.25, 0.0, 0.25, 0.50, 0.75, 1.0]
    n_u = len(u_cols)
    verts: list[tuple[float, float, float]] = []
    for y_s in y_stations:
        x_e, z_e = sample_keel_edge(y_s)
        # Taper crown gently to 0 at fore/aft splice stations so seam blends flush into fuselage
        end_fade = min(1.0, max(0.0, (y_s - (-2.44)) / 0.45), max(0.0, (6.40 - y_s) / 0.45))
        crown = 0.022 * end_fade
        for u in u_cols:
            verts.append((u * x_e, y_s, z_e - crown * (1.0 - u * u)))

    faces: list[tuple[int, int, int, int]] = []
    for iy in range(len(y_stations) - 1):
        for iu in range(n_u - 1):
            a = iy * n_u + iu
            b = iy * n_u + iu + 1
            c = (iy + 1) * n_u + iu + 1
            d = (iy + 1) * n_u + iu
            # Winding oriented strictly downward (-Z outward normal)
            faces.append((a, d, c, b))

    me = bpy.data.meshes.new("BellyBombBaySkin")
    me.from_pydata(verts, [], faces)
    me.update()
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.normal_update()
    for f in bm.faces:
        if f.normal.z > 0.0:
            f.normal_flip()
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    me.update()

    obj = bpy.data.objects.new("BellyBombBaySkin", me)
    col.objects.link(obj)
    obj.data.materials.append(mat)
    set_smooth_shading(obj)
    return obj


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
        orphan_verts = [v for v in bm.verts if not v.link_faces]
        if orphan_verts:
            bmesh.ops.delete(bm, geom=orphan_verts, context="VERTS")
        degen_faces = [f for f in bm.faces if f.calc_area() < 1e-6]
        if degen_faces:
            bmesh.ops.delete(bm, geom=degen_faces, context="FACES")
            orphan_verts = [v for v in bm.verts if not v.link_faces]
            if orphan_verts:
                bmesh.ops.delete(bm, geom=orphan_verts, context="VERTS")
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


def split_wide_nacelle_rings(
    fuse_obj: bpy.types.Object,
    col: bpy.types.Collection,
    x_thresh: float = 1.20,
) -> tuple[bpy.types.Object, bpy.types.Object]:
    """Separate out stray nacelle cowling bands (|x| > 1.2 m) stored inside source fuselage meshes."""
    dup_body = duplicate_mesh(fuse_obj, fuse_obj.name + "_body", col)
    dup_nac = duplicate_mesh(fuse_obj, fuse_obj.name + "_nac", col)
    for dup, keep_wide in ((dup_body, False), (dup_nac, True)):
        bm = bmesh.new()
        bm.from_mesh(dup.data)
        mw = dup.matrix_world
        to_del = [
            f for f in bm.faces
            if (abs((mw @ f.calc_center_median()).x) > x_thresh) != keep_wide
        ]
        if to_del:
            bmesh.ops.delete(bm, geom=to_del, context="FACES")
        orphan = [v for v in bm.verts if not v.link_faces]
        if orphan:
            bmesh.ops.delete(bm, geom=orphan, context="VERTS")
        bm.to_mesh(dup.data)
        bm.free()
        dup.data.update()
    return dup_body, dup_nac


def rebuild_vertical_rudder(
    fin_static: bpy.types.Object,
    fin_envelope: bpy.types.Object,
    col: bpy.types.Collection,
    mat: bpy.types.Material,
    z_bot: float = 0.84,
    z_top: float = 3.84,
    hinge_y_bot: float = -7.36,
    rake_deg: float = 4.17,
    gap: float = 0.008,
    n_span: int = 24,
    n_chord: int = 10,
) -> tuple[bpy.types.Object, bpy.types.Object, Vector, Vector]:
    """Rebuild the tall raked Wellington Rudder around a straight circular-nose sternpost.

    Uses horizontal +/-X ray-casts against *fin_envelope* to sample the exact outer mould line,
    bisects *fin_static* along the straight raked sternpost plane (`+rake_deg` aft) above `z_bot`,
    caps the fin cove & bottom rib, and sets the Rudder origin directly on the raked hinge axis.
    """
    dg = bpy.context.evaluated_depsgraph_get()
    ev = fin_envelope.evaluated_get(dg)
    me = ev.to_mesh()
    mw = fin_envelope.matrix_world
    verts_env = [mw @ v.co for v in me.vertices]
    polys_env = [list(p.vertices) for p in me.polygons]
    ev.to_mesh_clear()
    bvh = BVHTree.FromPolygons(verts_env, polys_env)

    def x_width(y: float, z: float) -> tuple[float, float] | None:
        hl = bvh.ray_cast(Vector((-1.5, y, z)), Vector((1.0, 0.0, 0.0)), 3.0)[0]
        hr = bvh.ray_cast(Vector((1.5, y, z)), Vector((-1.0, 0.0, 0.0)), 3.0)[0]
        if hl is None or hr is None or hr.x <= hl.x:
            return None
        return float(hl.x), float(hr.x)

    def trailing_y(z: float, y_start: float) -> float:
        y = y_start
        last = y_start
        while y > y_start - 2.6:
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

    tan_r = math.tan(math.radians(rake_deg))

    def axis_y(z: float) -> float:
        return hinge_y_bot - tan_r * (z - z_bot)

    z0 = z_bot + 0.010
    z1 = z_top - 0.015
    stations = [z0 + (z1 - z0) * i / (n_span - 1) for i in range(n_span)]

    def cosine_u(n: int) -> list[float]:
        return [0.5 * (1.0 - math.cos(math.pi * i / (n - 1))) for i in range(n)]

    rings = []
    radii = []
    te_map = {}
    arc = [math.radians(a) for a in (90, 60, 30, 0, -30, -60, -90)]
    for z in stations:
        yc = axis_y(z)
        y_te = trailing_y(z, yc + 0.02)
        if y_te > yc - 0.12:
            y_te = yc - 0.12
        te_map[z] = y_te
        xw = x_width(yc, z)
        if xw is None:
            xw = (-0.018, 0.018)
        xc = 0.5 * (xw[0] + xw[1])
        r = max(0.012, 0.5 * (xw[1] - xw[0]) * 0.94)
        radii.append(r)

        port_pts, stbd_pts = [], []
        for u in cosine_u(n_chord)[:-1]:
            y = y_te + u * (yc - y_te)
            w = x_width(y, z)
            if w is None:
                # Taper cleanly toward TE
                hw = max(0.003, r * (0.15 + 0.85 * u))
                xl, xr = xc - hw, xc + hw
            else:
                xl, xr = w
                if xr - xl < 0.005:
                    m = 0.5 * (xl + xr)
                    xl, xr = m - 0.0025, m + 0.0025
            stbd_pts.append((xr, y, z))
            port_pts.append((xl, y, z))
        # Nose circular arc centered on (xc, yc, z) from +X (90 deg) through +Y nose (0 deg) to -X (-90 deg)
        nose = [(xc + r * math.sin(a), yc + r * math.cos(a), z) for a in arc]
        ring = stbd_pts + nose + list(reversed(port_pts))
        rings.append(ring)

    # Smoothly close tip cap slightly above z1 so top of rudder is rounded
    z_cap = stations[-1] + 0.014
    yc_top = axis_y(stations[-1])
    y_te_top = te_map[stations[-1]]
    cap_ring = []
    for p in rings[-1]:
        px, py, _ = p
        cap_ring.append((px * 0.35, 0.5 * (yc_top + y_te_top) + (py - 0.5 * (yc_top + y_te_top)) * 0.72, z_cap))
    rings.append(cap_ring)

    rudder_obj = loft("Rudder", rings, col, mat, cap_start=True, cap_end=True, split_angle_deg=32.0)

    # Set origin directly on mid-height raked sternpost hinge axis
    z_mid = 0.5 * (z_bot + z_top)
    pivot = Vector((0.0, axis_y(z_mid), z_mid))
    # Blender hinge axis pointing +Z, raked aft (-Y as +Z increases): (0, -sin(rake), cos(rake))
    axis = Vector((0.0, -math.sin(math.radians(rake_deg)), math.cos(math.radians(rake_deg)))).normalized()
    for v in rudder_obj.data.vertices:
        v.co -= pivot
    rudder_obj.location = pivot
    rudder_obj.data.update()

    # Exact plane bisection of fin_static along y = axis_y(z) + gap (plane_no pointing forward +Y)
    # Equation: y + tan_r * (z - z_bot) - (hinge_y_bot + gap) = 0 -> normal = (0, 1, tan_r)
    plane_co = Vector((0.0, axis_y(z_mid) + gap, z_mid))
    plane_no = Vector((0.0, 1.0, tan_r)).normalized()
    bm = bmesh.new()
    bm.from_mesh(fin_static.data)
    mw_f = fin_static.matrix_world
    mwi_f = mw_f.inverted()
    bm.transform(mw_f)
    bmesh.ops.bisect_plane(
        bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
        plane_co=plane_co, plane_no=plane_no,
    )
    bmesh.ops.bisect_plane(
        bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
        plane_co=(0.0, 0.0, z_bot), plane_no=(0.0, 0.0, 1.0),
    )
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

    # Build sealed vertical fin sternpost cove channel & bottom end-rib
    max_r = max(radii)
    t_skin = 0.005
    cove_rings = []
    cove_zs = [z_bot + (z1 - z_bot) * i / (n_span - 1) for i in range(n_span)]
    for z in cove_zs:
        yc_ = axis_y(z) + gap
        ys_ = axis_y(z) + max_r + gap
        wc = x_width(yc_, z) or (-0.02, 0.02)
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
    # Cap bottom of sternpost cove at z_bot strictly FORWARD of the raked rudder hinge
    # so Fin never overlaps Rudder aft of axis_y(z_bot) + gap!
    y_s0 = axis_y(z_bot) + max_r + gap
    y_t0 = axis_y(z_bot) + gap
    stbd_b, port_b = [], []
    for u in cosine_u(n_chord):
        y = y_s0 + u * (y_t0 - y_s0)
        w = x_width(y, z_bot + 0.01) or (-0.03, 0.03)
        stbd_b.append((w[1] - 0.001, y, z_bot))
        port_b.append((w[0] + 0.001, y, z_bot))
    base = len(c_verts)
    c_verts.extend(stbd_b + list(reversed(port_b)))
    c_faces.append(tuple(range(base, base + len(stbd_b) * 2)))

    cme = bpy.data.meshes.new("FinCove")
    cme.from_pydata(c_verts, [], c_faces)
    cme.update()
    cove_obj = bpy.data.objects.new("FinCove", cme)
    col.objects.link(cove_obj)
    cove_obj.data.materials.append(mat)
    for p in cme.polygons:
        p.use_smooth = False

    print(
        f"[rudder] z=[{z_bot:.2f}..{z_cap:.2f}] rake={rake_deg:.2f}deg "
        f"axis_B={tuple(round(v, 4) for v in axis)} axis_G={godot_axis(axis)} "
        f"pivot_B={tuple(round(v, 4) for v in pivot)} fin_faces_cut={len(drop)}"
    )
    return rudder_obj, cove_obj, axis, pivot


def build_two_segment_flap(
    side: float,
    side_lbl: str,
    wing_main: bpy.types.Object,
    wing_env: bpy.types.Object,
    col: bpy.types.Collection,
    mat: bpy.types.Material,
) -> tuple[bpy.types.Object, list[bpy.types.Object], Vector, Vector]:
    """Build the Wellington trailing-edge flap (`|x| = 3.52..6.76 m`, outboard of Hercules nacelle).

    Uses a single straight circular-nose hinge axis via `rebuild_trailing_surface` so LE tear
    stays < 1 mm across the full flap throw with zero nacelle or aileron overlap.
    """
    y_out0, y_out1 = chord_fraction_hinge([wing_env], side, 3.52, 6.76, 0.77, y_probe=2.2)
    surf = rebuild_trailing_surface(
        f"Flap{side_lbl}", side, 3.52, 6.76, y_out0, y_out1,
        [wing_main], [wing_env], col, mat,
        gap=0.008, end_gap=0.012, n_span=10, n_chord=8, te_fit_degree=None,
    )
    return surf.obj, [surf.cove], surf.axis, surf.pivot


def _ensure_box_uvs(obj: bpy.types.Object) -> None:
    if obj is None or obj.type != "MESH" or not obj.data.polygons:
        return
    if not obj.data.uv_layers:
        obj.data.uv_layers.new(name="UVMap")
    uv_layer = obj.data.uv_layers.active.data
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


def _extract_islands_by_bbox(
    src: bpy.types.Object | None,
    pred,
    new_name: str,
    col: bpy.types.Collection,
) -> bpy.types.Object | None:
    """Move connected face islands matching `pred(mn, mx)` out of `src` into a new mesh object."""
    if src is None or src.type != "MESH" or not src.data.polygons:
        return None
    bm = bmesh.new()
    bm.from_mesh(src.data)
    mw = src.matrix_world
    mwi = mw.inverted()
    bm.transform(mw)
    seen: set[bmesh.types.BMFace] = set()
    keep_idx: set[int] = set()
    bm.faces.ensure_lookup_table()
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
        vs = [v.co for fc in comp for v in fc.verts]
        mn = Vector((min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs)))
        mx = Vector((max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs)))
        if pred(mn, mx):
            keep_idx.update(fc.index for fc in comp)
    if not keep_idx:
        bm.free()
        return None

    bm_ext = bmesh.new()
    bm_ext.from_mesh(src.data)
    bm_ext.transform(mw)
    bm_ext.faces.ensure_lookup_table()
    drop_ext = [f for f in bm_ext.faces if f.index not in keep_idx]
    if drop_ext:
        bmesh.ops.delete(bm_ext, geom=drop_ext, context="FACES")
    orph_ext = [v for v in bm_ext.verts if not v.link_faces]
    if orph_ext:
        bmesh.ops.delete(bm_ext, geom=orph_ext, context="VERTS")
    me_ext = bpy.data.meshes.new(new_name)
    bm_ext.to_mesh(me_ext)
    bm_ext.free()
    me_ext.update()
    obj_ext = bpy.data.objects.new(new_name, me_ext)
    col.objects.link(obj_ext)
    for m in src.data.materials:
        obj_ext.data.materials.append(m)
    _ensure_box_uvs(obj_ext)
    set_smooth_shading(obj_ext)

    drop_src = [f for f in bm.faces if f.index in keep_idx]
    bmesh.ops.delete(bm, geom=drop_src, context="FACES")
    orph_src = [v for v in bm.verts if not v.link_faces]
    if orph_src:
        bmesh.ops.delete(bm, geom=orph_src, context="VERTS")
    bm.transform(mwi)
    bm.to_mesh(src.data)
    bm.free()
    src.data.update()
    return obj_ext


def _tube_bm(bm: bmesh.types.BMesh, pts: list[tuple[float, float, float]], r: float, segs: int = 6, closed: bool = False) -> None:
    vecs = [Vector(p) for p in pts]
    if len(vecs) < 2:
        return
    rings = []
    for i, p in enumerate(vecs):
        d = (vecs[1] - vecs[0]) if i == 0 else ((vecs[-1] - vecs[-2]) if i == len(vecs) - 1 else (vecs[i + 1] - vecs[i - 1]))
        n = d.normalized() if d.length > 1e-6 else Vector((0.0, 1.0, 0.0))
        u = n.cross(Vector((0.0, 0.0, 1.0)) if abs(n.z) < 0.9 else Vector((1.0, 0.0, 0.0))).normalized()
        v = n.cross(u).normalized()
        rings.append([bm.verts.new(p + (u * math.cos(math.tau * k / segs) + v * math.sin(math.tau * k / segs)) * r) for k in range(segs)])
    count = len(vecs) if closed else len(vecs) - 1
    for i in range(count):
        ni = (i + 1) % len(vecs)
        for k in range(segs):
            kn = (k + 1) % segs
            bm.faces.new((rings[i][k], rings[i][kn], rings[ni][kn], rings[ni][k]))
    if not closed:
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])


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


def _child_empty(
    name: str,
    parent: bpy.types.Object,
    col: bpy.types.Collection,
    rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> bpy.types.Object:
    obj = bpy.data.objects.new(name, None)
    obj.empty_display_type = "PLAIN_AXES"
    obj.empty_display_size = 0.25
    obj.location = (0.0, 0.0, 0.0)
    obj.rotation_euler = rot
    col.objects.link(obj)
    obj.parent = parent
    obj.matrix_parent_inverse = Matrix.Identity(4)
    bpy.context.view_layer.update()
    return obj


def _attach_to_parent_local(obj: bpy.types.Object, parent: bpy.types.Object) -> None:
    """Bake `obj`'s current world geometry into `parent`'s local frame with identity transform."""
    bpy.context.view_layer.update()
    local_xf = parent.matrix_world.inverted() @ obj.matrix_world
    obj.data.transform(local_xf)
    obj.data.update()
    obj.parent = parent
    obj.matrix_parent_inverse = Matrix.Identity(4)
    obj.location = (0.0, 0.0, 0.0)
    obj.rotation_euler = (0.0, 0.0, 0.0)
    obj.scale = (1.0, 1.0, 1.0)
    bpy.context.view_layer.update()


def _build_wellington_exterior_fn20_tail(
    col_ext: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
    tail_bulkhead: bpy.types.Object | None,
) -> None:
    """Build the exterior Frazer-Nash FN.20 quad-.303 tail turret (Spec 0103 / ADR-0054).

    Mounted at exact `gunners.json` pivot Body [-8.65, 0.0, -0.15] -> Blender (0.0, -8.65, +0.15)
    aft of the elliptical Wellington sternpost (`Y = -8.54`), clearing the rudder base (`Z = +0.85`).
    `ExteriorTurretYaw_tail` starts rotated `-180 deg` around `+Z` so local `+Y` points aft (`-Y`).
    """
    pivot = Vector((0.0, -8.65, 0.15))
    hide_cap = empty_node("ExteriorHideCap_tail", pivot, col_ext)
    if tail_bulkhead is not None:
        _attach_to_parent_local(tail_bulkhead, hide_cap)

    yaw_node = _child_empty("ExteriorTurretYaw_tail", hide_cap, col_ext, rot=(0.0, 0.0, -math.pi))
    pitch_node = _child_empty("ExteriorTurretPitch_tail", yaw_node, col_ext, rot=(0.0, 0.0, 0.0))

    # 1. Curved Frazer-Nash FN.20 Perspex cupola (local +Y = aft, y = -0.11..+0.54 -> world Y = -8.54..-9.19)
    n_seg = 24
    cupola_stations = (
        (-0.11, -0.07, 0.48, 0.65),
        (0.05,  -0.06, 0.47, 0.66),
        (0.20,  -0.06, 0.44, 0.63),
        (0.33,  -0.08, 0.37, 0.53),
        (0.44,  -0.12, 0.25, 0.37),
        (0.51,  -0.16, 0.11, 0.17),
        (0.54,  -0.18, 0.02, 0.04),
    )
    rings = [
        [(rx * math.cos(math.tau * k / n_seg), ly, zc + rz * math.sin(math.tau * k / n_seg)) for k in range(n_seg)]
        for ly, zc, rx, rz in cupola_stations
    ]
    glass_obj = loft(
        "TailTurretGlass", rings, col_ext, mats["glass"],
        cap_start=False, cap_end=True, smooth=True, split_angle_deg=50.0,
    )
    bm_g = bmesh.new()
    bm_g.from_mesh(glass_obj.data)
    bm_g.normal_update()
    for f in bm_g.faces:
        c = f.calc_center_median()
        if f.normal.dot(Vector((c.x, c.y + 0.14, c.z + 0.08))) < 0.0:
            f.normal_flip()
    bm_g.to_mesh(glass_obj.data)
    bm_g.free()
    _ensure_box_uvs(glass_obj)
    glass_obj.parent = yaw_node
    glass_obj.matrix_parent_inverse = Matrix.Identity(4)

    # 2. Structural Perspex mullions, gun-slot fairings, armoured shadow cradle & rear gunner silhouette
    bm_f = bmesh.new()
    _tube_bm(bm_f, rings[0], 0.022, segs=6, closed=True)
    _tube_bm(bm_f, rings[2], 0.015, segs=6, closed=True)
    _tube_bm(bm_f, rings[4], 0.012, segs=6, closed=True)
    for idx in (0, 3, 6, 9, 12, 15, 18, 21):
        _tube_bm(bm_f, [ring[idx] for ring in rings], 0.014, segs=6, closed=False)
    for sx in (-0.24, 0.24):
        bmesh.ops.create_cube(
            bm_f, size=1.0,
            matrix=Matrix.Translation((sx, 0.14, 0.0)) @ Matrix.Diagonal((0.18, 0.34, 0.10, 1.0)),
        )
    bmesh.ops.create_cube(
        bm_f, size=1.0,
        matrix=Matrix.Translation((0.0, 0.06, -0.18)) @ Matrix.Diagonal((0.40, 0.32, 0.50, 1.0)),
    )
    _cyl_bm(bm_f, (0.0, 0.02, 0.16), (0.0, 0.02, 0.34), 0.088, 0.082, segs=12)
    bmesh.ops.recalc_face_normals(bm_f, faces=bm_f.faces)
    me_f = bpy.data.meshes.new("TailTurretFrame")
    bm_f.to_mesh(me_f)
    bm_f.free()
    frame_obj = bpy.data.objects.new("TailTurretFrame", me_f)
    col_ext.objects.link(frame_obj)
    apply_material(frame_obj, mats["cockpit_dark"])
    _ensure_box_uvs(frame_obj)
    set_smooth_shading(frame_obj)
    frame_obj.parent = yaw_node
    frame_obj.matrix_parent_inverse = Matrix.Identity(4)

    # 3. Cast metallic mounting collar ring mating flush into sternpost (ly = -0.10 -> world Y = -8.55)
    bm_c = bmesh.new()
    collar_ring = [(0.51 * math.cos(math.tau * k / n_seg), -0.10, -0.07 + 0.67 * math.sin(math.tau * k / n_seg)) for k in range(n_seg)]
    _tube_bm(bm_c, collar_ring, 0.032, segs=8, closed=True)
    bmesh.ops.recalc_face_normals(bm_c, faces=bm_c.faces)
    me_c = bpy.data.meshes.new("TailTurretCollar")
    bm_c.to_mesh(me_c)
    bm_c.free()
    collar_obj = bpy.data.objects.new("TailTurretCollar", me_c)
    col_ext.objects.link(collar_obj)
    apply_material(collar_obj, mats["metal_strut"])
    _ensure_box_uvs(collar_obj)
    set_smooth_shading(collar_obj)
    collar_obj.parent = yaw_node
    collar_obj.matrix_parent_inverse = Matrix.Identity(4)

    # 4. 4x .303 Browning Mk II guns under ExteriorTurretPitch_tail (exact gunners.json offsets & 0.66 m len!)
    bm_g4 = bmesh.new()
    for gx in (-0.30, -0.18, 0.18, 0.30):
        _cyl_bm(bm_g4, (gx, -0.08, 0.0), (gx, 0.14, 0.0), 0.028, 0.026, segs=8)
        _cyl_bm(bm_g4, (gx, 0.14, 0.0), (gx, 0.44, 0.0), 0.021, 0.019, segs=8)
        _cyl_bm(bm_g4, (gx, 0.44, 0.0), (gx, 0.61, 0.0), 0.012, 0.011, segs=8)
        _cyl_bm(bm_g4, (gx, 0.61, 0.0), (gx, 0.66, 0.0), 0.011, 0.018, segs=8)
    bmesh.ops.recalc_face_normals(bm_g4, faces=bm_g4.faces)
    me_g4 = bpy.data.meshes.new("TailTurretGuns")
    bm_g4.to_mesh(me_g4)
    bm_g4.free()
    guns_obj = bpy.data.objects.new("TailTurretGuns", me_g4)
    col_ext.objects.link(guns_obj)
    apply_material(guns_obj, mats["gun_metal"])
    _ensure_box_uvs(guns_obj)
    set_smooth_shading(guns_obj)
    guns_obj.parent = pitch_node
    guns_obj.matrix_parent_inverse = Matrix.Identity(4)


def articulate_exterior_turrets(col_ext: bpy.types.Collection, mats: dict[str, bpy.types.Material]) -> None:
    """Split Wellington exterior FN.5 nose turret & chin blocker into Spec 0095 contract nodes
    and build the complete exterior Frazer-Nash FN.20 quad-.303 tail turret (Spec 0103).
    """
    t_glass = bpy.data.objects.get("TurretGlass")
    hw_mesh = bpy.data.objects.get("ExteriorHardware")
    tb_obj = bpy.data.objects.get("TurretBulkheads")

    # 1. Articulated FN.5 nose turret (pivot Body [8.50, 0.0, 0.22] -> Blender (0.0, 8.50, -0.22))
    nose_piv = Vector((0.0, 8.50, -0.22))
    hide_nose = empty_node("ExteriorHideCap_nose", nose_piv, col_ext)
    yaw_nose = _child_empty("ExteriorTurretYaw_nose", hide_nose, col_ext)
    pitch_nose = _child_empty("ExteriorTurretPitch_nose", yaw_nose, col_ext)

    nose_glass = _extract_islands_by_bbox(
        t_glass, lambda mn, mx: mx.y > 7.90 and mn.z > -0.60, "NoseTurretGlass", col_ext,
    )
    if nose_glass is not None:
        _attach_to_parent_local(nose_glass, yaw_nose)

    nose_guns = _extract_islands_by_bbox(
        hw_mesh, lambda mn, mx: mx.y > 8.95, "NoseTurretGuns", col_ext,
    )
    if nose_guns is not None:
        _attach_to_parent_local(nose_guns, pitch_nose)

    nose_frame = _extract_islands_by_bbox(
        hw_mesh, lambda mn, mx: mx.y > 7.90 and mn.z >= -0.60, "NoseTurretFrame", col_ext,
    )
    if nose_frame is not None:
        _attach_to_parent_local(nose_frame, yaw_nose)

    # 2. ExteriorHideCap_bombardier (lower chin exterior frame grid + nose aft bulkhead)
    bomb_piv = Vector((0.0, 7.72, -0.66))
    hide_bomb = empty_node("ExteriorHideCap_bombardier", bomb_piv, col_ext)
    chin_frame = _extract_islands_by_bbox(
        hw_mesh, lambda mn, mx: mx.y > 7.90 and mn.z < -0.60, "NoseChinFrame", col_ext,
    )
    if chin_frame is not None:
        _attach_to_parent_local(chin_frame, hide_bomb)
    nose_bulk = _extract_islands_by_bbox(
        tb_obj, lambda mn, mx: mx.y > 6.50, "NoseTurretBulkhead", col_ext,
    )
    if nose_bulk is not None:
        _attach_to_parent_local(nose_bulk, hide_bomb)

    # 3. CRITICAL Spec 0103 fix: build complete exterior FN.20 quad-.303 tail turret!
    tail_bulk = _extract_islands_by_bbox(
        tb_obj, lambda mn, mx: mn.y < -7.50, "TailTurretBulkhead", col_ext,
    )
    _build_wellington_exterior_fn20_tail(col_ext, mats, tail_bulk)


def update_turrets_from_blend() -> None:
    """Update saved `wellington-bx.blend` with articulated FN.5 nose & new FN.20 tail turret,
    preserving the shipped airframe UVs & baked textures, and export `wellington-bx_lod0.glb`.
    """
    bpy.ops.wm.open_mainfile(filepath=OUT_BLEND)
    # Ensure external skin textures resolve to this workspace's TEX_DIR before export
    for img in bpy.data.images:
        if img.name.startswith("wellington_bx_"):
            cand = os.path.join(TEX_DIR, img.name)
            if os.path.exists(cand):
                img.filepath = cand
                img.reload()
    col_ext = bpy.data.collections.get("Exterior") or bpy.context.scene.collection
    fallback_mats = create_common_materials(TEX_DIR, "wellington_bx", load_airframe=False)
    mats = {
        "glass": bpy.data.materials.get("glass") or fallback_mats["glass"],
        "cockpit_dark": bpy.data.materials.get("cockpit_dark") or fallback_mats["cockpit_dark"],
        "metal_strut": bpy.data.materials.get("metal_strut") or fallback_mats["metal_strut"],
        "gun_metal": bpy.data.materials.get("gun_metal") or fallback_mats["gun_metal"],
    }
    if bpy.data.objects.get("ExteriorHideCap_tail") is None:
        articulate_exterior_turrets(col_ext, mats)
    close_skin()  # spec 0119: nothing see-through where the game culls back faces
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    export_aircraft_glb(OUT_GLB)
    tris = sum(len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH")
    print(f"[wellington-bx] updated turrets from blend -> {OUT_GLB} ({tris} polys)")


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=SRC_GLB)

    # Rotate 180 deg Z (nose -Y -> +Y), level -8.0 deg about X, shift CoG to (0, 0, 0)
    rot_z = Matrix.Rotation(math.pi, 4, "Z")
    rot_x = Matrix.Rotation(math.radians(-8.0), 4, "X")
    base_xform = Matrix.Translation((0.0, 0.0, -2.55)) @ rot_x @ rot_z

    meshes = [o for o in list(bpy.data.objects) if o.type == "MESH"]
    by_name = {o.name: o for o in meshes}

    for o in meshes:
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = Matrix.Identity(4)
        o.data.transform(base_xform @ mw)
        o.data.update()
        o.data.materials.clear()
        set_smooth_shading(o)

    for o in list(bpy.data.objects):
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)

    col_ext = bpy.data.collections.new("Exterior")
    col_cock = bpy.data.collections.new("Cockpit")
    col_env = bpy.data.collections.new("TmpEnv")
    bpy.context.scene.collection.children.link(col_ext)
    bpy.context.scene.collection.children.link(col_cock)
    bpy.context.scene.collection.children.link(col_env)

    mats = create_common_materials(TEX_DIR, "wellington_bx", load_airframe=False)

    # Keep undecimated wing+tailplane & fuselage envelopes for razor-accurate hinge ray-casting!
    wt_env = join_objects(
        [duplicate_mesh(by_name["Object_17"], "W17Env", col_env),
         duplicate_mesh(by_name["Object_18"], "W18Env", col_env)],
        "WingTailEnv", col_env,
    )
    wing_env, tail_env = bisect_split(wt_env, "WingEnv", "TailEnv", (0.0, -3.50, 0.0), (0.0, 1.0, 0.0), col_env)
    bpy.data.objects.remove(wt_env, do_unlink=True)

    # Separate stray nacelle rings (|x| > 1.2) from Object_8/9/10 before joining fuselage!
    f8_body, f8_nac = split_wide_nacelle_rings(by_name["Object_8"], col_ext)
    f9_body, f9_nac = split_wide_nacelle_rings(by_name["Object_9"], col_ext)
    f10_body, f10_nac = split_wide_nacelle_rings(by_name["Object_10"], col_ext)
    for old_nm in ("Object_8", "Object_9", "Object_10"):
        bpy.data.objects.remove(by_name[old_nm], do_unlink=True)

    fuse_env = join_objects(
        [duplicate_mesh(f8_body, "F8Env", col_env),
         duplicate_mesh(f9_body, "F9Env", col_env),
         duplicate_mesh(f10_body, "F10Env", col_env)],
        "FuseEnv", col_env,
    )

    # 1. Fuselage: join & weld split top/side/bottom shells BEFORE decimating so chines stay watertight,
    #    then splice the closed flush bomb-bay belly skin before bisecting Front/Center/Rear/Fin!
    fuse_all = join_objects([f8_body, f9_body, f10_body], "FuseAll", col_ext)
    weld_and_orient(fuse_all, dist=0.0025)
    decimate(fuse_all, 0.20)
    belly_skin = build_closed_belly_panel(fuse_env, col_ext, mats["airframe"])
    fuse_all = join_objects([fuse_all, belly_skin], "FuseAll", col_ext)
    # Strip internal horizontal fin-base floor sheet (z ~ 0.72..0.78 inside fin root) and
    # orient every fuselage/fin face strictly outward (fixes fin top cap & turret rim flips).
    bm_fo = bmesh.new()
    bm_fo.from_mesh(fuse_all.data)
    bm_fo.normal_update()
    fin_floor = [
        f for f in bm_fo.faces
        if abs(f.calc_center_median().x) < 0.17
        and f.calc_center_median().y < -5.80
        and 0.70 < f.calc_center_median().z < 0.80
        and abs(f.normal.z) > 0.88
    ]
    if fin_floor:
        bmesh.ops.delete(bm_fo, geom=fin_floor, context="FACES")
        orphan_fo = [v for v in bm_fo.verts if not v.link_faces]
        if orphan_fo:
            bmesh.ops.delete(bm_fo, geom=orphan_fo, context="VERTS")
    bm_fo.normal_update()
    for f in bm_fo.faces:
        c = f.calc_center_median()
        if c.z > 3.70 and c.y < -5.20 and abs(f.normal.z) > 0.5:
            # Flat top cap of vertical fin must point strictly upward (+Z)
            if f.normal.z < 0.0:
                f.normal_flip()
        elif c.z > 0.70 and c.y < -5.20:
            # Tall vertical fin walls: outward is +/-X
            if abs(c.x) > 0.01 and f.normal.x * c.x < 0.0:
                f.normal_flip()
        else:
            radial = Vector((c.x, 0.0, c.z + 0.45))
            if radial.length > 0.05 and f.normal.dot(radial) < -0.15:
                f.normal_flip()
    bm_fo.normal_update()
    bm_fo.to_mesh(fuse_all.data)
    bm_fo.free()
    fuse_all.data.update()

    f_front, fuse_mid_aft = bisect_split(
        fuse_all, "FuselageFront", "FuseMidAft", (0.0, 5.10, 0.0), (0.0, 1.0, 0.0), col_ext, keep_normals_from=fuse_env
    )
    f_center, fuse_aft_all = bisect_split(
        fuse_mid_aft, "FuselageCenter", "FuseAftAll", (0.0, 1.50, 0.0), (0.0, 1.0, 0.0), col_ext, keep_normals_from=fuse_env
    )
    bpy.data.objects.remove(fuse_all, do_unlink=True)
    bpy.data.objects.remove(fuse_mid_aft, do_unlink=True)

    # Split tall Fin (z >= 0.84 and y <= -5.20) cleanly from FuselageRear
    fin_upper, fuse_rear_low = bisect_split(
        fuse_aft_all, "FinCand", "FuseRearLow", (0.0, 0.0, 0.84), (0.0, 0.0, 1.0), col_ext, keep_normals_from=fuse_env
    )
    # Any faces in FinCand forward of y = -5.20 belong to FuselageRear dorsal spine
    rear_spine_hi, fin_obj = bisect_split(
        fin_upper, "RearSpineHi", "Fin", (0.0, -5.20, 0.0), (0.0, 1.0, 0.0), col_ext, keep_normals_from=fuse_env
    )
    f_rear = join_objects([fuse_rear_low, rear_spine_hi], "FuselageRear", col_ext)
    bpy.data.objects.remove(fuse_aft_all, do_unlink=True)
    bpy.data.objects.remove(fin_upper, do_unlink=True)

    rudder, fin_cove, rudder_axis, rudder_piv = rebuild_vertical_rudder(
        fin_obj, fuse_env, col_ext, mats["airframe"],
        z_bot=0.84, z_top=3.84, hinge_y_bot=-7.36, rake_deg=4.17, gap=0.008, n_span=16, n_chord=8,
    )
    fin_obj = join_objects([fin_obj, fin_cove], "Fin", col_ext)

    # 2. Wing + Tailplane: join & weld upper/lower skins (stripping internal rib sheets) BEFORE decimation!
    wt_all = join_objects([by_name["Object_17"], by_name["Object_18"]], "WingTailAll", col_ext)
    weld_and_orient(wt_all, dist=0.0025, remove_internal_x_ribs=True)
    decimate(wt_all, 0.19)
    wing_main, stab = bisect_split(
        wt_all, "WingMain", "Tailplane", (0.0, -3.50, 0.0), (0.0, 1.0, 0.0), col_ext
    )
    bpy.data.objects.remove(wt_all, do_unlink=True)
    # Split L/R halves before swept bisection so left-side aft-swept cuts can never clip starboard skin!
    wing_r, wing_l = bisect_split(wing_main, "WingR", "WingL", (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), col_ext)
    stab_r, stab_l = bisect_split(stab, "StabR", "StabL", (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), col_ext)
    bpy.data.objects.remove(wing_main, do_unlink=True)
    bpy.data.objects.remove(stab, do_unlink=True)

    # 2a. Ailerons (5.80 m narrow-chord Frise, |x| = 6.80..12.60 m, fixed rounded wingtip outboard!)
    ail_hy_root_l, ail_hy_tip_l = chord_fraction_hinge([wing_env], -1.0, 6.80, 12.60, 0.77, y_probe=2.2)
    ail_hy_root_r, ail_hy_tip_r = chord_fraction_hinge([wing_env], +1.0, 6.80, 12.60, 0.77, y_probe=2.2)
    # Symmetrize hinge Y across L/R to guarantee mirror perfection
    ail_hy_root = 0.5 * (ail_hy_root_l + ail_hy_root_r)
    ail_hy_tip = 0.5 * (ail_hy_tip_l + ail_hy_tip_r)
    surf_ail_l = rebuild_trailing_surface(
        "AileronL", -1.0, 6.80, 12.60, ail_hy_root, ail_hy_tip,
        [wing_l], [wing_env], col_ext, mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=16, n_chord=8, te_fit_degree=None,
    )
    surf_ail_r = rebuild_trailing_surface(
        "AileronR", +1.0, 6.80, 12.60, ail_hy_root, ail_hy_tip,
        [wing_r], [wing_env], col_ext, mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=16, n_chord=8, te_fit_degree=None,
    )

    # 2b. Flaps (two-segment split around Hercules nacelles, sharing ONE straight hinge axis per side!)
    flp_l, flp_coves_l, flp_axis_l, flp_piv_l = build_two_segment_flap(
        -1.0, "L", wing_l, wing_env, col_ext, mats["airframe"]
    )
    flp_r, flp_coves_r, flp_axis_r, flp_piv_r = build_two_segment_flap(
        +1.0, "R", wing_r, wing_env, col_ext, mats["airframe"]
    )

    # 2c. Elevators (|x| = 0.34..4.42 m, clearing tail turret sternpost & keeping rounded tailplane tips!)
    el_hy_root_l, el_hy_tip_l = chord_fraction_hinge([tail_env], -1.0, 0.34, 4.42, 0.60, y_probe=-7.4)
    el_hy_root_r, el_hy_tip_r = chord_fraction_hinge([tail_env], +1.0, 0.34, 4.42, 0.60, y_probe=-7.4)
    el_hy_root = 0.5 * (el_hy_root_l + el_hy_root_r)
    el_hy_tip = 0.5 * (el_hy_tip_l + el_hy_tip_r)
    surf_el_l = rebuild_trailing_surface(
        "ElevatorL", -1.0, 0.34, 4.42, el_hy_root, el_hy_tip,
        [stab_l], [tail_env], col_ext, mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=12, n_chord=8, te_fit_degree=None,
    )
    surf_el_r = rebuild_trailing_surface(
        "ElevatorR", +1.0, 0.34, 4.42, el_hy_root, el_hy_tip,
        [stab_r], [tail_env], col_ext, mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=12, n_chord=8, te_fit_degree=None,
    )

    ail_l, ail_r = surf_ail_l.obj, surf_ail_r.obj
    elev_l, elev_r = surf_el_l.obj, surf_el_r.obj

    # Clean up temporary envelopes
    for o in list(col_env.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(col_env)

    # Tuck control-surface coves (built from undecimated envelopes) cleanly inside the
    # decimated host wing/tailplane skins so downward-facing cove ceilings never poke above upper skin.
    def tuck_cove_inside_skin(cove: bpy.types.Object, host: bpy.types.Object, inset: float = 0.010) -> None:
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
            for dy_probe in (0.0, 0.035, 0.08):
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

    tuck_cove_inside_skin(surf_ail_l.cove, wing_l, inset=0.014)
    tuck_cove_inside_skin(surf_ail_r.cove, wing_r, inset=0.014)
    for fc in flp_coves_l:
        tuck_cove_inside_skin(fc, wing_l, inset=0.010)
    for fc in flp_coves_r:
        tuck_cove_inside_skin(fc, wing_r, inset=0.010)
    tuck_cove_inside_skin(surf_el_l.cove, stab_l, inset=0.008)
    tuck_cove_inside_skin(surf_el_r.cove, stab_r, inset=0.008)

    # Merge coves into their static hosts BEFORE tagging/joining
    wing_main = join_objects([wing_l, wing_r, surf_ail_l.cove, surf_ail_r.cove, *flp_coves_l, *flp_coves_r], "WingMain", col_ext)
    stab = join_objects([stab_l, stab_r, surf_el_l.cove, surf_el_r.cove], "Tailplane", col_ext)

    # 3. Nacelles & Bristol Hercules Cowlings — weld top/side/bottom BEFORE decimation,
    #    tagged `part_tag = 5` (SMOOTH SHEET METAL, NO geodetic weave!)
    nacelles = join_objects(
        [by_name["Object_13"], by_name["Object_14"], by_name["Object_15"],
         by_name["Object_12"], by_name["Object_24"], f8_nac, f9_nac, f10_nac],
        "Nacelles", col_ext,
    )
    weld_and_orient(nacelles, dist=0.0025)
    decimate(nacelles, 0.24)
    decimate(by_name["Object_6"], 0.28)   # glazing

    # Tag part_tag BEFORE joining nacelles into ExteriorStatic so vertex attributes survive join!
    set_tag_attribute(wing_main, 1)
    set_tag_attribute(stab, 2)
    set_tag_attribute(nacelles, 5)  # 5 = smooth aluminum sheet-metal cowlings & nacelles!
    set_tag_attribute(by_name["Object_20"], 5)
    set_tag_attribute(by_name["Object_22"], 5)
    ext_static = join_objects(
        [wing_main, stab, nacelles, by_name["Object_20"], by_name["Object_22"]],
        "ExteriorStatic", col_ext,
    )

    for o, t in (
        (f_front, 0), (f_center, 0), (f_rear, 0),
        (ail_l, 1), (ail_r, 1), (flp_l, 1), (flp_r, 1),
        (elev_l, 2), (elev_r, 2), (rudder, 7), (fin_obj, 7),
    ):
        set_tag_attribute(o, t)

    # 4. Glass split: separate loose glazing islands first so pilot greenhouse is exact
    glz = by_name["Object_6"]
    bpy.ops.object.select_all(action="DESELECT")
    glz.select_set(True)
    bpy.context.view_layer.objects.active = glz
    bpy.ops.mesh.separate(type="LOOSE")
    glz_parts = [o for o in bpy.data.objects if o.name.startswith("Object_6")]
    pilot_glz_parts, turret_glz_parts = [], []
    for o in glz_parts:
        mn, mx = obj_bbox(o)
        if mx.y > 5.0 and mn.y < 7.0 and mx.z > 0.25:
            pilot_glz_parts.append(o)
        else:
            turret_glz_parts.append(o)
    pilot_glz = join_objects(pilot_glz_parts, "PilotGlazingAll", col_ext)
    turret_glass = join_objects(turret_glz_parts, "TurretGlass", col_ext)

    # Build BVH of pilot canopy glass to distinguish exterior canopy frames from interior junk in Object_4!
    pg_verts = [pilot_glz.matrix_world @ v.co for v in pilot_glz.data.vertices]
    pg_polys = [list(p.vertices) for p in pilot_glz.data.polygons]
    pilot_glass_bvh = BVHTree.FromPolygons(pg_verts, pg_polys)

    # Split pilot glazing cleanly at Y = 6.26 into Canopy (front windscreen) & CanopyHoodGlass (aft greenhouse)
    canopy_glass, canopy_hood = bisect_split(
        pilot_glz, "Canopy", "CanopyHoodGlass", (0.0, 6.26, 0.0), (0.0, 1.0, 0.0), col_ext
    )
    bpy.data.objects.remove(pilot_glz, do_unlink=True)

    # 5. Object_4: extract props, circular main/tail wheels (+ alloy hubs), struts/forks,
    #    canopy frames (`WindscreenFrame`/`CanopyHoodFrame`), and strip low-poly interior junk!
    o4 = by_name["Object_4"]
    bpy.ops.object.select_all(action="DESELECT")
    o4.select_set(True)
    bpy.context.view_layer.objects.active = o4
    bpy.ops.mesh.separate(type="LOOSE")
    o4_parts = [o for o in bpy.data.objects if o.name.startswith("Object_4")]

    prop_l_parts, prop_r_parts = [], []
    tyre_l_parts, tyre_r_parts = [], []
    hub_l_parts, hub_r_parts = [], []
    tw_tyre_parts, tw_hub_parts, tw_fork_parts = [], [], []
    strut_l_parts, strut_r_parts = [], []
    ws_frame_parts, hood_frame_parts = [], []
    hw_parts = []
    stripped_interior = 0

    for o in o4_parts:
        mn, mx = obj_bbox(o)
        c = (mn + mx) * 0.5
        dx, dy, dz = mx.x - mn.x, mx.y - mn.y, mx.z - mn.z

        # Twin Hercules propellers
        if c.y > 5.65 and 1.2 < abs(c.x) < 5.5 and mx.y < 6.80:
            (prop_l_parts if c.x < 0 else prop_r_parts).append(o)
            continue

        # Skip ALL static open bomb bay doors & bay sidewalls baked into reference display mesh
        # across the full 8.74 m bomb bay (y in [-2.50, +6.45], eliminating hanging fore/aft doors!).
        if abs(c.x) < 0.90 and -2.50 < c.y < 6.45 and mn.z < -1.38:
            bpy.data.objects.remove(o, do_unlink=True)
            continue

        # Skip source museum cutaway/inspection patch plastered across the fin/rudder root seam
        if abs(c.x) < 0.22 and -7.80 < c.y < -7.00 and 0.85 < c.z < 1.65:
            bpy.data.objects.remove(o, do_unlink=True)
            continue

        # Skip source museum circular ribbed waist cutaway hatch smudging rear 'Y' squadron code
        if 0.65 < abs(c.x) < 0.90 and -3.95 < c.y < -2.90 and -0.65 < c.z < 0.35:
            bpy.data.objects.remove(o, do_unlink=True)
            continue

        # Cockpit zone (Y = 5.20..6.78, |X| < 0.60, Z = -0.50..0.75):
        # separate exterior canopy frames vs low-poly interior junk!
        if abs(c.x) < 0.60 and 5.20 < c.y < 6.78 and mn.z > -0.50 and mx.z < 0.74:
            # Check distance of part vertices to pilot glass surface
            verts_list = list(o.data.vertices)
            step = max(1, len(verts_list) // 16)
            sample_vs = [o.matrix_world @ v.co for v in verts_list[::step]]
            dists = [pilot_glass_bvh.find_nearest(v)[3] for v in sample_vs]
            max_d = max(dists) if dists else 9.0
            mean_d = sum(dists) / len(dists) if dists else 9.0
            if mean_d < 0.045 and max_d < 0.085 and mn.z > 0.12:
                # Genuine exterior greenhouse mullion/bow frame bar!
                (ws_frame_parts if c.y >= 6.58 else hood_frame_parts).append(o)
            else:
                # Source low-poly seat / stick / panel junk inside cockpit — discard!
                bpy.data.objects.remove(o, do_unlink=True)
                stripped_interior += 1
            continue

        # Main undercarriage (tyre + concentric circular hub vs static struts)
        if 2.4 < abs(c.x) < 4.2 and 1.5 < c.y < 4.4 and mn.z < -1.6:
            is_left = c.x < 0
            # Main tyre: dy ~ 1.30, dz ~ 1.30, dx ~ 0.42
            if dy > 1.10 and dz > 1.10 and abs(dy - dz) < 0.05:
                (tyre_l_parts if is_left else tyre_r_parts).append(o)
            # Main circular alloy hub/rim: dy ~ 0.632, dz ~ 0.632, centered near (2.93, 3.055, -2.323)
            elif 0.55 < dy < 0.72 and 0.55 < dz < 0.72 and abs(dy - dz) < 0.03:
                (hub_l_parts if is_left else hub_r_parts).append(o)
            else:
                (strut_l_parts if is_left else strut_r_parts).append(o)
            continue

        # Tail undercarriage: strictly separate circular tyre & circular hub from static fork/axle!
        if abs(c.x) < 0.45 and -7.40 < c.y < -6.50 and mn.z < -0.80:
            # Circular tailwheel tyre: dy ~ 0.521, dz ~ 0.520, dx ~ 0.180
            if 0.45 < dy < 0.60 and 0.45 < dz < 0.60 and abs(dy - dz) < 0.03:
                tw_tyre_parts.append(o)
            # Circular tailwheel alloy hub: dy ~ 0.306, dz ~ 0.305
            elif 0.25 < dy < 0.36 and 0.25 < dz < 0.36 and abs(dy - dz) < 0.02:
                tw_hub_parts.append(o)
            else:
                tw_fork_parts.append(o)
            continue

        hw_parts.append(o)

    print(
        f"[wellington-bx] o4: propL={len(prop_l_parts)} propR={len(prop_r_parts)} "
        f"tyreL={len(tyre_l_parts)}+{len(hub_l_parts)}hub tyreR={len(tyre_r_parts)}+{len(hub_r_parts)}hub "
        f"strutL={len(strut_l_parts)} strutR={len(strut_r_parts)} "
        f"tw={len(tw_tyre_parts)}+{len(tw_hub_parts)}hub+{len(tw_fork_parts)}fork "
        f"wsFrm={len(ws_frame_parts)} hoodFrm={len(hood_frame_parts)} "
        f"stripped_cockpit_junk={stripped_interior} hw={len(hw_parts)}"
    )

    prop_l_mesh = join_objects(prop_l_parts, "PropBladesL", col_ext) if prop_l_parts else None
    prop_r_mesh = join_objects(prop_r_parts, "PropBladesR", col_ext) if prop_r_parts else None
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

    # Keep wheels smooth (0.32), trim frame/hw to stay well under 60k LOD0 tri budget
    for m, r in (
        (prop_l_mesh, 0.22), (prop_r_mesh, 0.22),
        (tyre_l_mesh, 0.32), (tyre_r_mesh, 0.32), (tw_tyre_mesh, 0.32),
        (ws_frame_mesh, 0.45), (hood_frame_mesh, 0.45),
        (hw_mesh, 0.18),
    ):
        if m is not None:
            decimate(m, r)

    # 6. Pack shared UV atlas, bake buffers + Cycles AO, synthesize Bomber Command Night PBR skin
    painted = [f_front, f_center, f_rear, ext_static, fin_obj, ail_l, ail_r, flp_l, flp_r, elev_l, elev_r, rudder]
    pack_shared_uv_atlas(painted, margin=0.0025)
    bake_buffers_and_ao(painted, CACHE_DIR, TEX_DIR, "wellington_bx", size=2048, ao_size=1024, ao_samples=24)
    subprocess.check_call(["python3", SKIN_SCRIPT, CACHE_DIR, TEX_DIR])
    mats = create_common_materials(TEX_DIR, "wellington_bx", load_airframe=True)

    for o in painted:
        apply_material(o, mats["airframe"])
    apply_material(canopy_glass, mats["glass"])
    apply_material(canopy_hood, mats["glass"])
    apply_material(turret_glass, mats["glass"])
    if ws_frame_mesh:
        apply_material(ws_frame_mesh, mats["cockpit_dark"])
    if hood_frame_mesh:
        apply_material(hood_frame_mesh, mats["cockpit_dark"])
    if hw_mesh:
        apply_material(hw_mesh, mats["hot_steel"])
    for o in (prop_l_mesh, prop_r_mesh):
        if o:
            apply_material(o, mats["prop_blade"])
    for o in (tyre_l_mesh, tyre_r_mesh, tw_tyre_mesh):
        if o:
            apply_material(o, mats["tyre"])
    for o in (hub_l_mesh, hub_r_mesh, tw_hub_mesh):
        if o:
            apply_material(o, mats["metal_hub"])
    for o in (strut_l_mesh, strut_r_mesh, tw_fork_mesh):
        if o:
            apply_material(o, mats["metal_strut"])

    # 7. Twin propeller hierarchies aligned cleanly to symmetric Hercules nacelle centerlines
    prop_y = 0.5 * (obj_center(prop_l_mesh).y + obj_center(prop_r_mesh).y) if (prop_l_mesh and prop_r_mesh) else 5.75
    prop_z = 0.5 * (obj_center(prop_l_mesh).z + obj_center(prop_r_mesh).z) if (prop_l_mesh and prop_r_mesh) else -0.37
    for side, pmesh, sx in (("L", prop_l_mesh, -2.93), ("R", prop_r_mesh, 2.93)):
        piv = Vector((sx, prop_y, prop_z))
        emp = empty_node(f"Propeller{side}", piv, col_ext)
        if pmesh:
            pmesh.name = f"PropellerBlades{side}"
            repivot_and_parent(pmesh, piv, emp)

    # Note: Control surfaces (AileronL/R, FlapL/R, ElevatorL/R, Rudder) ALREADY have their exact
    # origins placed directly on their fitted straight hinge axes by rebuild_trailing_surface /
    # rebuild_vertical_rudder — NEVER overwrite their pivots with bounding-box mx.y!

    # 8. Canopy hood hierarchy (with POPULATED CanopyHoodFrame & WindscreenFrame!)
    hood_piv = obj_center(canopy_hood) if len(canopy_hood.data.vertices) else Vector((0.0, 5.85, 0.50))
    ch = empty_node("CanopyHood", hood_piv, col_ext)
    if hood_frame_mesh:
        repivot_and_parent(hood_frame_mesh, hood_piv, ch)
    else:
        empty_node("CanopyHoodFrame", hood_piv, col_ext, parent=ch)
    repivot_and_parent(canopy_hood, hood_piv, ch)
    if not ws_frame_mesh:
        empty_node("WindscreenFrame", (0.0, 6.45, 0.45), col_ext)

    # 9. Landing gear hierarchies (circular tyres + hubs spinning concentrically; forks/struts static!)
    wheel_report = {}
    for side, tyre, hub, strut, sx in (
        ("L", tyre_l_mesh, hub_l_mesh, strut_l_mesh, -2.93),
        ("R", tyre_r_mesh, hub_r_mesh, strut_r_mesh, 2.93),
    ):
        wh_piv = obj_center(tyre) if tyre else Vector((sx, 3.055, -2.323))
        top_piv = Vector((wh_piv.x, wh_piv.y, -0.35))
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
            }
            repivot_and_parent(tyre, wh_piv, th)
        if hub:
            repivot_and_parent(hub, wh_piv, th)

    tw_piv = obj_center(tw_tyre_mesh) if tw_tyre_mesh else Vector((0.0, -6.979, -1.278))
    tw_top = Vector((0.0, -6.72, -0.88))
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
        }
        repivot_and_parent(tw_tyre_mesh, tw_piv, twh)
    if tw_hub_mesh:
        repivot_and_parent(tw_hub_mesh, tw_piv, twh)

    # 10. Dark matte hull-conforming elliptical interior bulkheads recessed strictly inside the
    #     fuselage envelope (zero protrusion past FuselageFront/FuselageRear, >=15 cm outside
    #     cockpit intrusion_box) so open sternpost / transparent glazing never show hollow backfaces.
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
    for y_ctr, z_ctr, inset_scale, half_thick, z_lo_cap, z_hi_cap in (
        (5.05, -0.35, 0.90, 0.025, -1.60, 0.56),   # Aft cockpit bulkhead (15 cm aft of intrusion_box y=5.20)
        (7.45, -0.55, 0.88, 0.025, -1.35, 0.06),   # Frazer-Nash FN.5 nose turret aft bulkhead
        (-8.54, 0.00, 0.96, 0.025, -0.69, 0.68),   # Recessed elliptical tail-turret bay bulkhead (8 cm fwd of y=-8.62 lip)
    ):
        ring_pts: list[tuple[float, float]] = []
        origin = Vector((0.0, y_ctr, z_ctr))
        for k in range(n_seg):
            ang = math.tau * k / n_seg
            d = Vector((math.cos(ang), 0.0, math.sin(ang)))
            hit = hull_bvh.ray_cast(origin, d, 2.5)[0]
            if hit is None:
                # Fallback radial probe inward from outside
                hit = hull_bvh.ray_cast(origin + d * 2.5, -d, 2.5)[0]
            r = min((hit - origin).length if hit is not None else 0.40, 1.25) * inset_scale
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
    bmesh.ops.recalc_face_normals(tb_bm, faces=tb_bm.faces)
    tb_me = bpy.data.meshes.new("TurretBulkheads")
    tb_bm.to_mesh(tb_me)
    tb_bm.free()
    uv_layer = tb_me.uv_layers.new(name="UVMap")
    for poly in tb_me.polygons:
        for li in poly.loop_indices:
            co = tb_me.vertices[tb_me.loops[li].vertex_index].co
            uv_layer.data[li].uv = (co.x * 0.5 + 0.5, co.z * 0.5 + 0.5)
    tb_me.update()
    tb_mat = bpy.data.materials.new("turret_bay")
    tb_mat.use_nodes = True
    bsdf = tb_mat.node_tree.nodes.get("Principled BSDF")
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = (0.012, 0.012, 0.014, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.96
        bsdf.inputs["Metallic"].default_value = 0.0
    tb_obj = bpy.data.objects.new("TurretBulkheads", tb_me)
    col_ext.objects.link(tb_obj)
    apply_material(tb_obj, tb_mat)

    # 10b. Articulated exterior FN.5 nose turret, chin bombardier hide cap, and FN.20 quad tail turret
    articulate_exterior_turrets(col_ext, mats)

    # 11. Cockpit & contract stubs (placed cleanly inside cockpit well)
    empty_node("CockpitInterior", (0.0, 5.92, 0.45), col_cock)
    empty_node("CockpitStatic", (0.0, 5.92, 0.45), col_cock)
    empty_node("DamageSmokeAnchor", (0.0, 2.0, 0.1), col_ext)
    add_fallback_floor(col_cock, mats, center=(0.0, 5.92, -0.46), size=(0.80, 0.90, 0.03))
    add_needle_stubs(col_cock, mats, origin=(0.0, 6.40, 0.18))

    os.makedirs(os.path.dirname(OUT_BLEND), exist_ok=True)
    close_skin()  # spec 0119: nothing see-through where the game culls back faces
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    export_aircraft_glb(OUT_GLB)

    kinematics_summary = {
        "AileronL": {"godot_axis": godot_axis(surf_ail_l.axis), "pivot_B": [round(v, 4) for v in surf_ail_l.pivot]},
        "AileronR": {"godot_axis": godot_axis(surf_ail_r.axis), "pivot_B": [round(v, 4) for v in surf_ail_r.pivot]},
        "FlapL": {"godot_axis": godot_axis(flp_axis_l), "pivot_B": [round(v, 4) for v in flp_piv_l]},
        "FlapR": {"godot_axis": godot_axis(flp_axis_r), "pivot_B": [round(v, 4) for v in flp_piv_r]},
        "ElevatorL": {"godot_axis": godot_axis(surf_el_l.axis), "pivot_B": [round(v, 4) for v in surf_el_l.pivot]},
        "ElevatorR": {"godot_axis": godot_axis(surf_el_r.axis), "pivot_B": [round(v, 4) for v in surf_el_r.pivot]},
        "Rudder": {"godot_axis": godot_axis(rudder_axis), "pivot_B": [round(v, 4) for v in rudder_piv]},
        "wheels": wheel_report,
    }
    print("[wellington-bx] KINEMATICS=" + json.dumps(kinematics_summary))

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
        f"[wellington-bx] tris={tris} min={tuple(round(x, 3) for x in mn_all)} "
        f"max={tuple(round(x, 3) for x in mx_all)} "
        f"size={tuple(round(mx_all[i] - mn_all[i], 3) for i in range(3))}"
    )


if __name__ == "__main__":
    cli_args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if "--update-turrets-from-blend" in cli_args:
        update_turrets_from_blend()
    else:
        main()
