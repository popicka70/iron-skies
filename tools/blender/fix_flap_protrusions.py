"""Repair deployed-flap protruding structures across shipped aircraft .blend/.glb files.

Fixes three classes of 3D geometry defects where static airframe structures protrude
through or remain suspended inside deployed flaps across 15 affected aircraft:

1. **Nacelle / radiator cutouts** (`ar234-b2`, `b17g`, `b25j`, `bf110-g4`, `halifax-b3`,
   `he111-h16`, `ju88-a4`, `lancaster-b1`, `spitfire-mk9`, `spitfire-mk14`):
   bisects `FlapL`/`FlapR` (or child `FlapSurfaceL`/`FlapSurfaceR`) cleanly at the
   nacelle or underwing-radiator flank planes, moves the excised airframe band into the
   static hull (`ExteriorSkin`/`ExteriorStatic`) so the closed-flap (`flap = 0`)
   silhouette and 4K UV paint stay bit-exact, and caps all new cut ends with outward
   normals inheriting adjacent UVs.
2. **Articulated flap track / hinge fairings** (`ar234-b2`, `b24j`, `bf110-g4`,
   `halifax-b3`, `he111-h16`, `lancaster-b1`, `p38j`):
   bisects each underwing `FlapTrack`/`FlapHinge`/`FlapFairing` canoe along the local
   flap hinge plane, keeping the forward half static (capped aft) and moving the aft half
   into `FlapL`/`FlapR` (capped forward, UVs preserved) so it pivots downward cleanly
   with the flap instead of stabbing upward through it.
3. **Overhanging root fairings, underwing radiators & antennas** (`c47`, `p38j`,
   `bf110-g4`, `fw190-a8`, `fw190-d9`):
   trims `c47` `WingRootFairing` and `p38j` `WingRootFilletL/R` ahead of the flap hinge
   line outboard of the fuselage root, shifts `bf110-g4` underwing coolant radiator baths
   forward ahead of the 0.78c flap hinge, and moves `fw190-a8`/`fw190-d9` port
   `MoraneWhip` antenna onto the fixed wing box ahead of `FlapL`.

Run inside Blender (wrapped in the shared Blender lock):

    flock -w 1800 /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python-exit-code 1 --python tools/blender/fix_flap_protrusions.py -- --all
"""

from __future__ import annotations

import argparse
import os
import sys
from collections import defaultdict
from typing import Callable

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BLENDER_DIR = os.path.dirname(os.path.abspath(__file__))
if BLENDER_DIR not in sys.path:
    sys.path.insert(0, BLENDER_DIR)

BUILDER_NAME_MAP: dict[str, str] = {
    "ar234-b2": "build_ar234_b2.py",
    "b17g": "build_b17g.py",
    "b24j": "build_b24j.py",
    "b25j": "build_b25j.py",
    "bf110-g4": "build_bf110.py",
    "c47": "build_c47.py",
    "fw190-a8": "build_fw190.py",
    "fw190-d9": "build_fw190d.py",
    "halifax-b3": "build_halifax_b3.py",
    "he111-h16": "build_he111.py",
    "ju88-a4": "build_ju88.py",
    "lancaster-b1": "build_lancaster_b1.py",
    "p38j": "build_p38j.py",
    "spitfire-mk9": "build_spitfire.py",
    "spitfire-mk14": "build_spitfire_mk14.py",
}

ALL_TARGETS: tuple[str, ...] = tuple(BUILDER_NAME_MAP.keys())


def _flap_mesh_obj(side: str) -> bpy.types.Object:
    """Return the MESH object holding FlapL or FlapR geometry."""
    for name in (f"FlapSurface{side}", f"Flap{side}"):
        obj = bpy.data.objects.get(name)
        if obj is not None and obj.type == "MESH":
            return obj
    raise KeyError(f"Missing flap mesh object for side {side}")


def _static_skin_obj() -> bpy.types.Object:
    """Return the static airframe skin mesh (ExteriorSkin or ExteriorStatic)."""
    for name in ("ExteriorSkin", "ExteriorStatic"):
        obj = bpy.data.objects.get(name)
        if obj is not None and obj.type == "MESH":
            return obj
    raise KeyError("Missing ExteriorSkin / ExteriorStatic object")


def _snapshot_custom_normals(me: bpy.types.Mesh) -> dict[tuple[int, int], Vector] | None:
    if not me.has_custom_normals:
        return None
    raw = np.empty(len(me.loops) * 3, dtype=np.float64)
    me.corner_normals.foreach_get("vector", raw)
    # Use 1-based keys so any newly bisected/created bmesh element (default layer value 0)
    # automatically falls back to freshly computed normals instead of colliding with index 0.
    return {
        (p.index + 1, me.loops[li].vertex_index + 1): Vector(raw[3 * li : 3 * li + 3])
        for p in me.polygons
        for li in p.loop_indices
    }


def _tag_bm_sources(bm: bmesh.types.BMesh) -> tuple[bmesh.types.BMLayerItem, bmesh.types.BMLayerItem]:
    f_layer = bm.faces.layers.int.new("fp_src_f")
    v_layer = bm.verts.layers.int.new("fp_src_v")
    for f in bm.faces:
        f[f_layer] = f.index + 1
    for v in bm.verts:
        v[v_layer] = v.index + 1
    return f_layer, v_layer


def _write_bm_preserving_normals(
    obj: bpy.types.Object,
    bm: bmesh.types.BMesh,
    old_normals: dict[tuple[int, int], Vector] | None,
    f_layer: bmesh.types.BMLayerItem | None,
    v_layer: bmesh.types.BMLayerItem | None,
) -> None:
    me = obj.data
    custom_list: list[Vector] | None = None
    if old_normals is not None and f_layer is not None and v_layer is not None:
        bm.normal_update()
        custom_list = []
        for f in bm.faces:
            sf = f[f_layer]
            fn = f.normal.copy()
            for lp in f.loops:
                key = (sf, lp.vert[v_layer])
                if sf > 0 and key in old_normals:
                    custom_list.append(old_normals[key])
                else:
                    custom_list.append(lp.vert.normal.copy() if f.smooth and lp.vert.normal.length > 1e-6 else fn)
    if f_layer is not None:
        bm.faces.layers.int.remove(f_layer)
    if v_layer is not None:
        bm.verts.layers.int.remove(v_layer)
    bm.to_mesh(me)
    bm.free()
    if custom_list is not None:
        me.normals_split_custom_set(custom_list)
    me.update()


def _world_islands(bm: bmesh.types.BMesh, mw: Matrix) -> list[list[bmesh.types.BMFace]]:
    """Group faces into spatially welded connected components (1 mm weld tolerates EdgeSplit)."""
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    wcos = [mw @ v.co for v in bm.verts]
    grid: dict[tuple[int, int, int], list[int]] = defaultdict(list)
    for i, c in enumerate(wcos):
        grid[(round(c.x * 1000), round(c.y * 1000), round(c.z * 1000))].append(i)
    parent = list(range(len(bm.verts)))

    def root(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for vs in grid.values():
        r0 = root(vs[0])
        for v in vs[1:]:
            parent[root(v)] = r0
    for f in bm.faces:
        r0 = root(f.verts[0].index)
        for v in f.verts[1:]:
            parent[root(v.index)] = r0
    groups: dict[int, list[bmesh.types.BMFace]] = defaultdict(list)
    for f in bm.faces:
        groups[root(f.verts[0].index)].append(f)
    return list(groups.values())


def _island_bbox(faces: list[bmesh.types.BMFace], mw: Matrix) -> tuple[Vector, Vector]:
    pts = [mw @ v.co for f in faces for v in f.verts]
    return (
        Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
        Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))),
    )


def _flap_hinge_y_at_x(flap_obj: bpy.types.Object, x_world: float) -> tuple[float, float]:
    """Slice flap world triangles at x_world and return (y_le, y_te) in Blender coords (+Y fwd)."""
    me = flap_obj.data
    me.calc_loop_triangles()
    mw = flap_obj.matrix_world
    wcos = [mw @ v.co for v in me.vertices]
    ys: list[float] = []
    for tri in me.loop_triangles:
        p = [wcos[i] for i in tri.vertices]
        xs = [q.x for q in p]
        if min(xs) <= x_world <= max(xs):
            for a, b in ((p[0], p[1]), (p[1], p[2]), (p[2], p[0])):
                if (a.x <= x_world <= b.x) or (b.x <= x_world <= a.x):
                    dx = b.x - a.x
                    if abs(dx) > 1e-9:
                        t = (x_world - a.x) / dx
                        ys.append(a.y + t * (b.y - a.y))
                    else:
                        ys.append(a.y)
                        ys.append(b.y)
    if not ys:
        # Fallback: nearest flap vertices by X
        near = sorted(wcos, key=lambda q: abs(q.x - x_world))[:40]
        ys = [q.y for q in near]
    return max(ys), min(ys)


def _cap_plane_boundary(
    bm: bmesh.types.BMesh,
    plane_co_loc: Vector,
    plane_no_loc: Vector,
    outward_dir_loc: Vector,
    uv_layer: bmesh.types.BMLayerItem | None,
    mat_index: int = 0,
    tol: float = 0.004,
) -> list[bmesh.types.BMFace]:
    """Fill open boundary loops lying on plane_co_loc/plane_no_loc with outward-facing caps."""
    n = plane_no_loc.normalized()
    out_n = outward_dir_loc.normalized()
    # Collect boundary edges whose both vertices lie on the cut plane.
    plane_edges = [
        e for e in bm.edges
        if e.is_boundary
        and abs((e.verts[0].co - plane_co_loc).dot(n)) <= tol
        and abs((e.verts[1].co - plane_co_loc).dot(n)) <= tol
    ]
    if len(plane_edges) < 3:
        return []

    # Record adjacent UV for each vertex on those boundary edges before capping.
    vert_uv: dict[int, tuple[float, float]] = {}
    if uv_layer is not None:
        for e in plane_edges:
            if e.link_faces:
                f_adj = e.link_faces[0]
                for lp in f_adj.loops:
                    if lp.vert in e.verts:
                        vert_uv[lp.vert.index] = (float(lp[uv_layer].uv.x), float(lp[uv_layer].uv.y))

    # Weld tiny split-edge duplicates along the cut plane ONLY among plane_edges' vertices?
    # Better: build ordered loops by spatial proximity of boundary edge endpoints so EdgeSplit
    # discontinuities don't prevent capping!
    # Find connected boundary edge chains using spatial vertex keys (0.5mm).
    def vkey(co: Vector) -> tuple[int, int, int]:
        return (round(co.x * 2000), round(co.y * 2000), round(co.z * 2000))

    # Merge coincident vertices on plane_edges so edgeloop_fill works cleanly, without touching rest.
    p_verts = list({v for e in plane_edges for v in e.verts})
    bmesh.ops.remove_doubles(bm, verts=p_verts, dist=0.0008)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()

    plane_edges = [
        e for e in bm.edges
        if e.is_boundary
        and abs((e.verts[0].co - plane_co_loc).dot(n)) <= tol
        and abs((e.verts[1].co - plane_co_loc).dot(n)) <= tol
    ]
    if len(plane_edges) < 3:
        return []

    # Refresh UV map after remove_doubles.
    vert_uv_co: dict[tuple[int, int, int], tuple[float, float]] = {}
    if uv_layer is not None:
        for e in plane_edges:
            if e.link_faces:
                for lp in e.link_faces[0].loops:
                    if lp.vert in e.verts:
                        vert_uv_co[vkey(lp.vert.co)] = (float(lp[uv_layer].uv.x), float(lp[uv_layer].uv.y))

    existing = set(bm.faces)
    res = bmesh.ops.edgeloop_fill(bm, edges=plane_edges, mat_nr=mat_index, use_smooth=False)
    new_faces = [f for f in res.get("faces", []) if f.is_valid and f not in existing]
    if not new_faces:
        res2 = bmesh.ops.triangle_fill(bm, edges=plane_edges, use_beauty=True, use_dissolve=False)
        new_faces = [g for g in res2.get("geom", []) if isinstance(g, bmesh.types.BMFace) and g.is_valid and g not in existing]

    for f in new_faces:
        f.material_index = mat_index
        f.smooth = False
        f.normal_update()
        if f.normal.dot(out_n) < 0.0:
            f.normal_flip()
            f.normal_update()
        if uv_layer is not None:
            for lp in f.loops:
                uv = vert_uv_co.get(vkey(lp.vert.co))
                if uv is not None:
                    lp[uv_layer].uv = uv
    return new_faces


def _append_faces_between_objects(
    dst_obj: bpy.types.Object,
    src_bm: bmesh.types.BMesh,
    src_world: Matrix,
    src_mat_names: list[str],
    faces_to_copy: list[bmesh.types.BMFace],
) -> int:
    """Append copies of faces_to_copy from src_bm into dst_obj preserving UVs & custom normals."""
    if not faces_to_copy:
        return 0
    dst_me = dst_obj.data
    old_normals = _snapshot_custom_normals(dst_me)
    dst_bm = bmesh.new()
    dst_bm.from_mesh(dst_me)
    f_layer, v_layer = _tag_bm_sources(dst_bm) if old_normals is not None else (None, None)

    src_uv = src_bm.loops.layers.uv.active
    dst_uv = dst_bm.loops.layers.uv.active
    if dst_uv is None and src_uv is not None:
        dst_uv = dst_bm.loops.layers.uv.new(src_uv.name)

    dst_mat_index_by_name = {m.name: i for i, m in enumerate(dst_me.materials) if m is not None}
    xform = dst_obj.matrix_world.inverted() @ src_world

    v_map: dict[bmesh.types.BMVert, bmesh.types.BMVert] = {}
    added = 0
    for f in faces_to_copy:
        new_vs = []
        for v in f.verts:
            if v not in v_map:
                nv = dst_bm.verts.new(xform @ v.co)
                if v_layer is not None:
                    nv[v_layer] = -1
                v_map[v] = nv
            new_vs.append(v_map[v])
        try:
            nf = dst_bm.faces.new(new_vs)
        except ValueError:
            # Duplicate face with same vertices -> duplicate vertices cleanly
            nf = dst_bm.faces.new([dst_bm.verts.new(xform @ v.co) for v in f.verts])
            if v_layer is not None:
                for nv in nf.verts:
                    nv[v_layer] = -1
        if f_layer is not None:
            nf[f_layer] = -1
        nf.smooth = f.smooth
        mname = src_mat_names[f.material_index] if f.material_index < len(src_mat_names) else ""
        nf.material_index = dst_mat_index_by_name.get(mname, 0)
        if src_uv is not None and dst_uv is not None:
            for s_lp, d_lp in zip(f.loops, nf.loops):
                d_lp[dst_uv].uv = s_lp[src_uv].uv.copy()
        added += 1

    _write_bm_preserving_normals(dst_obj, dst_bm, old_normals, f_layer, v_layer)
    return added


def cut_flap_spans(
    flap_obj: bpy.types.Object,
    static_obj: bpy.types.Object,
    cut_bands_abs_x: list[tuple[float, float]],
    side_sign: float,
    cap_cuts: bool = True,
    static_materials: tuple[str, ...] = ("airframe",),
) -> tuple[int, int]:
    """Excise nacelle/radiator span bands from flap_obj, moving static_materials into static_obj."""
    me = flap_obj.data
    mw = flap_obj.matrix_world
    mw_inv = mw.inverted()
    mat_names = [m.name if m else "" for m in me.materials]

    old_normals = _snapshot_custom_normals(me)
    bm = bmesh.new()
    bm.from_mesh(me)
    f_layer, v_layer = _tag_bm_sources(bm) if old_normals is not None else (None, None)
    uv_layer = bm.loops.layers.uv.active

    # Convert world X cut planes into flap local space (preserving exact UVs via bisect_plane).
    x_planes_world: list[float] = []
    for x0, x1 in cut_bands_abs_x:
        x_planes_world.extend([side_sign * x0, side_sign * x1])

    for xw in x_planes_world:
        p_loc = mw_inv @ Vector((xw, 0.0, 0.0))
        n_loc = (mw_inv.to_3x3() @ Vector((1.0, 0.0, 0.0))).normalized()
        geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=p_loc, plane_no=n_loc, dist=1e-5)

    # Mark newly created faces/verts from bisect with -1 if custom normals exist.
    bm.faces.ensure_lookup_table()
    bm.verts.ensure_lookup_table()

    # Partition faces: strictly inside any cut band (2 mm inset skips existing end-caps -> idempotent).
    def in_cut_band(f: bmesh.types.BMFace) -> bool:
        cx = (mw @ f.calc_center_median()).x
        ax = abs(cx)
        return any((x0 + 0.002) < ax < (x1 - 0.002) for x0, x1 in cut_bands_abs_x)

    excised_all = [f for f in bm.faces if in_cut_band(f)]
    if not excised_all:
        bm.free()
        return 0, 0

    # Build a separate BMesh for the excised static faces so we can cap their cut ends cleanly.
    bm_ex = bmesh.new()
    ex_uv = bm_ex.loops.layers.uv.new(uv_layer.name) if uv_layer is not None else None
    ex_vmap: dict[bmesh.types.BMVert, bmesh.types.BMVert] = {}
    excised_static_faces = [
        f for f in excised_all
        if (mat_names[f.material_index] if f.material_index < len(mat_names) else "") in static_materials
    ]
    for f in excised_static_faces:
        nvs = []
        for v in f.verts:
            if v not in ex_vmap:
                ex_vmap[v] = bm_ex.verts.new(v.co.copy())
            nvs.append(ex_vmap[v])
        try:
            nf = bm_ex.faces.new(nvs)
        except ValueError:
            nf = bm_ex.faces.new([bm_ex.verts.new(v.co.copy()) for v in f.verts])
        nf.smooth = f.smooth
        nf.material_index = f.material_index
        if uv_layer is not None and ex_uv is not None:
            for slp, dlp in zip(f.loops, nf.loops):
                dlp[ex_uv].uv = slp[uv_layer].uv.copy()

    # Cap excised static stub ends (outward along +/-X away from band center).
    if cap_cuts and excised_static_faces:
        for x0, x1 in cut_bands_abs_x:
            for xb, out_x in ((side_sign * x0, -side_sign), (side_sign * x1, side_sign)):
                p_loc = mw_inv @ Vector((xb, 0.0, 0.0))
                n_loc = (mw_inv.to_3x3() @ Vector((1.0, 0.0, 0.0))).normalized()
                out_loc = (mw_inv.to_3x3() @ Vector((out_x, 0.0, 0.0))).normalized()
                _cap_plane_boundary(bm_ex, p_loc, n_loc, out_loc, ex_uv, mat_index=0)

    moved_count = _append_faces_between_objects(
        static_obj, bm_ex, mw, mat_names, list(bm_ex.faces)
    )
    bm_ex.free()

    # Remove excised faces from moving flap and cap the new flap segment ends.
    bmesh.ops.delete(bm, geom=excised_all, context="FACES")
    bm.faces.ensure_lookup_table()
    bm.edges.ensure_lookup_table()

    capped = 0
    if cap_cuts:
        for x0, x1 in cut_bands_abs_x:
            # Flap inboard segment ends at side_sign * x0 (outward cap points toward band = +side_sign)
            # Flap outboard segment starts at side_sign * x1 (outward cap points toward band = -side_sign)
            for xb, out_x in ((side_sign * x0, side_sign), (side_sign * x1, -side_sign)):
                p_loc = mw_inv @ Vector((xb, 0.0, 0.0))
                n_loc = (mw_inv.to_3x3() @ Vector((1.0, 0.0, 0.0))).normalized()
                out_loc = (mw_inv.to_3x3() @ Vector((out_x, 0.0, 0.0))).normalized()
                new_caps = _cap_plane_boundary(bm, p_loc, n_loc, out_loc, uv_layer, mat_index=0)
                if f_layer is not None:
                    for cf in new_caps:
                        cf[f_layer] = -1
                capped += len(new_caps)

    _write_bm_preserving_normals(flap_obj, bm, old_normals, f_layer, v_layer)
    return moved_count, capped


def split_fairings_at_hinge(
    static_obj: bpy.types.Object,
    flap_l: bpy.types.Object,
    flap_r: bpy.types.Object,
    fairing_abs_xs: list[float],
    y_offset: float = -0.020,
) -> int:
    """Bisect underwing flap-track/hinge fairing islands at the local flap hinge plane.

    Forward half stays static (capped aft); aft half moves into FlapL/FlapR (capped fwd)
    so it pivots cleanly downward with the flap.
    """
    me = static_obj.data
    mw = static_obj.matrix_world
    mw_inv = mw.inverted()
    mat_names = [m.name if m else "" for m in me.materials]

    old_normals = _snapshot_custom_normals(me)
    bm = bmesh.new()
    bm.from_mesh(me)
    f_layer, v_layer = _tag_bm_sources(bm) if old_normals is not None else (None, None)
    uv_layer = bm.loops.layers.uv.active

    islands = _world_islands(bm, mw)
    # Identify target fairing islands by X center, narrow width, and face count.
    targets: list[tuple[float, float, list[bmesh.types.BMFace]]] = []
    for is_faces in islands:
        if len(is_faces) > 250:
            continue
        bmin, bmax = _island_bbox(is_faces, mw)
        width = bmax.x - bmin.x
        if width > 0.30:
            continue
        cx = 0.5 * (bmin.x + bmax.x)
        side_sign = -1.0 if cx < 0.0 else 1.0
        for fx in fairing_abs_xs:
            if abs(abs(cx) - fx) < 0.09:
                flap_obj = flap_l if side_sign < 0.0 else flap_r
                y_le, y_te = _flap_hinge_y_at_x(flap_obj, cx)
                # Ensure the fairing actually extends significantly aft of the hinge cut plane (idempotent).
                y_cut = y_le + y_offset
                if bmin.y < y_cut - 0.03 and bmax.y > y_te - 0.15:
                    targets.append((side_sign, y_cut, is_faces))
                break

    if not targets:
        bm.free()
        return 0

    moved_l_bm = bmesh.new()
    moved_r_bm = bmesh.new()
    uv_l = moved_l_bm.loops.layers.uv.new(uv_layer.name) if uv_layer is not None else None
    uv_r = moved_r_bm.loops.layers.uv.new(uv_layer.name) if uv_layer is not None else None

    total_moved = 0
    for side_sign, y_cut, is_faces in targets:
        p_loc = mw_inv @ Vector((0.0, y_cut, 0.0))
        n_loc = (mw_inv.to_3x3() @ Vector((0.0, 1.0, 0.0))).normalized()
        verts = list({v for f in is_faces for v in f.verts})
        edges = list({e for f in is_faces for e in f.edges})
        res = bmesh.ops.bisect_plane(
            bm, geom=verts + edges + is_faces, plane_co=p_loc, plane_no=n_loc, dist=1e-5
        )
        # Collect all faces belonging to this bisected island (original surviving + newly cut).
        cut_faces = [g for g in res["geom"] if isinstance(g, bmesh.types.BMFace) and g.is_valid]
        all_is = list({f for f in is_faces if f.is_valid} | set(cut_faces))

        aft_faces = [f for f in all_is if (mw @ f.calc_center_median()).y < y_cut]
        if not aft_faces:
            continue

        # Copy aft faces into a temporary island bmesh so we can cap its forward cut face cleanly.
        tmp_bm = bmesh.new()
        tmp_uv = tmp_bm.loops.layers.uv.new(uv_layer.name) if uv_layer is not None else None
        vmap: dict[bmesh.types.BMVert, bmesh.types.BMVert] = {}
        for f in aft_faces:
            nvs = []
            for v in f.verts:
                if v not in vmap:
                    vmap[v] = tmp_bm.verts.new(v.co.copy())
                nvs.append(vmap[v])
            try:
                nf = tmp_bm.faces.new(nvs)
            except ValueError:
                nf = tmp_bm.faces.new([tmp_bm.verts.new(v.co.copy()) for v in f.verts])
            nf.smooth = f.smooth
            nf.material_index = f.material_index
            if uv_layer is not None and tmp_uv is not None:
                for slp, dlp in zip(f.loops, nf.loops):
                    dlp[tmp_uv].uv = slp[uv_layer].uv.copy()

        # Cap forward opening of aft fairing piece (+Y outward).
        fwd_out = (mw_inv.to_3x3() @ Vector((0.0, 1.0, 0.0))).normalized()
        _cap_plane_boundary(tmp_bm, p_loc, n_loc, fwd_out, tmp_uv, mat_index=0)

        # Merge tmp_bm into moved_l_bm or moved_r_bm.
        dst_bm = moved_l_bm if side_sign < 0.0 else moved_r_bm
        dst_uv = uv_l if side_sign < 0.0 else uv_r
        tmap: dict[bmesh.types.BMVert, bmesh.types.BMVert] = {}
        for f in tmp_bm.faces:
            nvs = []
            for v in f.verts:
                if v not in tmap:
                    tmap[v] = dst_bm.verts.new(v.co.copy())
                nvs.append(tmap[v])
            try:
                nf = dst_bm.faces.new(nvs)
            except ValueError:
                nf = dst_bm.faces.new([dst_bm.verts.new(v.co.copy()) for v in f.verts])
            nf.smooth = f.smooth
            nf.material_index = f.material_index
            if tmp_uv is not None and dst_uv is not None:
                for slp, dlp in zip(f.loops, nf.loops):
                    dlp[dst_uv].uv = slp[tmp_uv].uv.copy()
            total_moved += 1
        tmp_bm.free()

        # Delete aft faces from static_obj and cap aft opening of forward static half (-Y outward).
        bmesh.ops.delete(bm, geom=aft_faces, context="FACES")
        bm.edges.ensure_lookup_table()
        # Only cap open boundary edges belonging to THIS island on y_cut!
        aft_out = (mw_inv.to_3x3() @ Vector((0.0, -1.0, 0.0))).normalized()
        # Restrict capping to edges near this fairing's X center by passing a local subset?
        # _cap_plane_boundary checks plane_edges across bm; filter by X proximity below:
        _cap_plane_boundary_in_x_band(
            bm, p_loc, n_loc, aft_out, uv_layer, mw,
            x_min=min((mw @ v.co).x for f in all_is if f.is_valid for v in f.verts) - 0.05,
            x_max=max((mw @ v.co).x for f in all_is if f.is_valid for v in f.verts) + 0.05,
            f_layer=f_layer,
        )

    _write_bm_preserving_normals(static_obj, bm, old_normals, f_layer, v_layer)

    if len(moved_l_bm.faces):
        _append_faces_between_objects(flap_l, moved_l_bm, mw, mat_names, list(moved_l_bm.faces))
    if len(moved_r_bm.faces):
        _append_faces_between_objects(flap_r, moved_r_bm, mw, mat_names, list(moved_r_bm.faces))
    moved_l_bm.free()
    moved_r_bm.free()
    return total_moved


def _cap_plane_boundary_in_x_band(
    bm: bmesh.types.BMesh,
    plane_co_loc: Vector,
    plane_no_loc: Vector,
    outward_dir_loc: Vector,
    uv_layer: bmesh.types.BMLayerItem | None,
    mw: Matrix,
    x_min: float,
    x_max: float,
    f_layer: bmesh.types.BMLayerItem | None = None,
    mat_index: int = 0,
    tol: float = 0.004,
) -> list[bmesh.types.BMFace]:
    n = plane_no_loc.normalized()
    out_n = outward_dir_loc.normalized()

    def on_plane_in_band(e: bmesh.types.BMEdge) -> bool:
        if not e.is_boundary:
            return False
        for v in e.verts:
            if abs((v.co - plane_co_loc).dot(n)) > tol:
                return False
            wx = (mw @ v.co).x
            if wx < x_min or wx > x_max:
                return False
        return True

    plane_edges = [e for e in bm.edges if on_plane_in_band(e)]
    if len(plane_edges) < 3:
        return []
    p_verts = list({v for e in plane_edges for v in e.verts})
    bmesh.ops.remove_doubles(bm, verts=p_verts, dist=0.0008)
    bm.edges.ensure_lookup_table()
    plane_edges = [e for e in bm.edges if on_plane_in_band(e)]
    if len(plane_edges) < 3:
        return []

    def vkey(co: Vector) -> tuple[int, int, int]:
        return (round(co.x * 2000), round(co.y * 2000), round(co.z * 2000))

    vert_uv_co: dict[tuple[int, int, int], tuple[float, float]] = {}
    if uv_layer is not None:
        for e in plane_edges:
            if e.link_faces:
                for lp in e.link_faces[0].loops:
                    if lp.vert in e.verts:
                        vert_uv_co[vkey(lp.vert.co)] = (float(lp[uv_layer].uv.x), float(lp[uv_layer].uv.y))

    existing = set(bm.faces)
    res = bmesh.ops.edgeloop_fill(bm, edges=plane_edges, mat_nr=mat_index, use_smooth=False)
    new_faces = [f for f in res.get("faces", []) if f.is_valid and f not in existing]
    if not new_faces:
        res2 = bmesh.ops.triangle_fill(bm, edges=plane_edges, use_beauty=True, use_dissolve=False)
        new_faces = [g for g in res2.get("geom", []) if isinstance(g, bmesh.types.BMFace) and g.is_valid and g not in existing]

    for f in new_faces:
        f.material_index = mat_index
        f.smooth = False
        f.normal_update()
        if f.normal.dot(out_n) < 0.0:
            f.normal_flip()
            f.normal_update()
        if f_layer is not None:
            f[f_layer] = -1
        if uv_layer is not None:
            for lp in f.loops:
                uv = vert_uv_co.get(vkey(lp.vert.co))
                if uv is not None:
                    lp[uv_layer].uv = uv
    return new_faces


def trim_c47_wing_root_fairing(static_obj: bpy.types.Object, flap_l: bpy.types.Object) -> int:
    """Compress C-47 WingRootFairing outboard of |x|=1.13 ahead of the flap hinge (watertight).

    Bisects the closed WingRootFairing island at x = +-1.12 and +-1.135 so the fuselage
    belly teardrop (|x| <= 1.12) stays intact, then linearly remaps Y of all vertices in
    |x| >= 1.13 into [y_hinge(x) + 0.04, y_max(x)] so the mesh stays 100% watertight with
    zero open edges or inside-out patches.
    """
    me = static_obj.data
    mw = static_obj.matrix_world
    mw_inv = mw.inverted()
    old_normals = _snapshot_custom_normals(me)
    bm = bmesh.new()
    bm.from_mesh(me)
    f_layer, v_layer = _tag_bm_sources(bm) if old_normals is not None else (None, None)

    islands = _world_islands(bm, mw)
    target_faces: list[bmesh.types.BMFace] = []
    for is_faces in islands:
        if not (100 <= len(is_faces) <= 500):
            continue
        bmin, bmax = _island_bbox(is_faces, mw)
        if bmin.x < -4.2 and bmax.x > 4.2 and bmin.y < -2.4:
            target_faces = is_faces
            break
    if not target_faces:
        bm.free()
        return 0

    y_le_in, _ = _flap_hinge_y_at_x(flap_l, -1.30)
    y_le_out, _ = _flap_hinge_y_at_x(flap_l, -4.40)

    def y_target(ax: float) -> float:
        t = max(0.0, min(1.0, (ax - 1.30) / (4.40 - 1.30)))
        return (y_le_in + t * (y_le_out - y_le_in)) + 0.04

    cur_faces = set(target_faces)
    for xw in (-1.135, -1.12, 1.12, 1.135):
        p_loc = mw_inv @ Vector((xw, 0.0, 0.0))
        n_loc = (mw_inv.to_3x3() @ Vector((1.0, 0.0, 0.0))).normalized()
        verts = list({v for f in cur_faces if f.is_valid for v in f.verts})
        edges = list({e for f in cur_faces if f.is_valid for e in f.edges})
        res = bmesh.ops.bisect_plane(
            bm, geom=verts + edges + list(cur_faces), plane_co=p_loc, plane_no=n_loc, dist=1e-5
        )
        cur_faces = {f for f in cur_faces if f.is_valid} | {
            g for g in res["geom"] if isinstance(g, bmesh.types.BMFace) and g.is_valid
        }

    # Group outboard vertices (|x| >= 1.13) by X ring (~1 cm bins) and remap Y cleanly ahead of flap hinge.
    out_verts = list({
        v for f in cur_faces if f.is_valid for v in f.verts if abs((mw @ v.co).x) >= 1.13
    })
    ring_bins: dict[int, list[bmesh.types.BMVert]] = defaultdict(list)
    for v in out_verts:
        ring_bins[round((mw @ v.co).x * 100)].append(v)

    moved = 0
    for _, rvs in ring_bins.items():
        wpts = [mw @ v.co for v in rvs]
        ax = sum(abs(p.x) for p in wpts) / len(wpts)
        y_lo = min(p.y for p in wpts)
        y_hi = max(p.y for p in wpts)
        y_tgt = y_target(ax)
        if y_lo >= y_tgt or (y_hi - y_lo) < 0.05:
            continue
        old_span = y_hi - y_lo
        new_span = max(0.05, y_hi - y_tgt)
        for v, wp in zip(rvs, wpts):
            frac = (y_hi - wp.y) / old_span  # 0 at LE, 1 at TE
            new_y = y_hi - frac * new_span
            if abs(new_y - wp.y) > 1e-6:
                v.co = mw_inv @ Vector((wp.x, new_y, wp.z))
                if v_layer is not None:
                    v[v_layer] = 0
                moved += 1

    # Recompute normals on the remapped island so shading stays crisp and outward.
    bmesh.ops.recalc_face_normals(bm, faces=[f for f in cur_faces if f.is_valid])
    if f_layer is not None:
        for f in cur_faces:
            if f.is_valid:
                f[f_layer] = 0

    _write_bm_preserving_normals(static_obj, bm, old_normals, f_layer, v_layer)
    return moved


def shift_islands_in_obj(
    obj: bpy.types.Object,
    pred: Callable[[list[bmesh.types.BMFace], Vector, Vector], bool],
    delta_world: Vector,
) -> int:
    """Translate matching loose islands inside obj by delta_world, preserving custom normals."""
    me = obj.data
    mw = obj.matrix_world
    delta_loc = mw.inverted().to_3x3() @ delta_world
    old_normals = _snapshot_custom_normals(me)
    bm = bmesh.new()
    bm.from_mesh(me)
    f_layer, v_layer = _tag_bm_sources(bm) if old_normals is not None else (None, None)

    moved_verts: set[bmesh.types.BMVert] = set()
    for is_faces in _world_islands(bm, mw):
        bmin, bmax = _island_bbox(is_faces, mw)
        if pred(is_faces, bmin, bmax):
            for f in is_faces:
                for v in f.verts:
                    moved_verts.add(v)
    for v in moved_verts:
        v.co += delta_loc

    _write_bm_preserving_normals(obj, bm, old_normals, f_layer, v_layer)
    return len(moved_verts)


def _wing_lower_z(static_obj: bpy.types.Object, xw: float, yw: float) -> float | None:
    me = static_obj.data
    me.calc_loop_triangles()
    mw = static_obj.matrix_world
    verts = [mw @ v.co for v in me.vertices]
    tris = [tuple(t.vertices) for t in me.loop_triangles]
    bvh = BVHTree.FromPolygons(verts, tris, all_triangles=True)
    hit, _, _, _ = bvh.ray_cast(Vector((xw, yw, -3.0)), Vector((0.0, 0.0, 1.0)), 6.0)
    return float(hit.z) if hit is not None else None


def repair_scene(aircraft: str) -> None:
    """Apply the exact flap-protrusion repairs for one aircraft in the open Blender scene."""
    bpy.context.view_layer.update()
    static_obj = _static_skin_obj()
    flap_l = _flap_mesh_obj("L")
    flap_r = _flap_mesh_obj("R")

    # 1. Nacelle / radiator cutouts
    cutout_specs: dict[str, tuple[list[tuple[float, float]], bool]] = {
        "ar234-b2": ([(1.59, 2.41)], True),
        "b17g": ([(2.92, 3.52), (6.38, 7.06)], True),
        "b25j": ([(2.22, 3.48)], True),
        "bf110-g4": ([(2.04, 2.86)], True),
        "halifax-b3": ([(3.38, 4.16)], True),
        "he111-h16": ([(2.58, 3.10)], True),
        "ju88-a4": ([(2.34, 3.10)], True),
        "lancaster-b1": ([(2.98, 4.04), (7.30, 8.02)], True),
        "spitfire-mk9": ([(0.86, 1.34)], False),
        "spitfire-mk14": ([(0.83, 1.47)], False),
    }
    if aircraft in cutout_specs:
        bands, cap_cuts = cutout_specs[aircraft]
        ml, cl = cut_flap_spans(flap_l, static_obj, bands, -1.0, cap_cuts=cap_cuts)
        mr, cr = cut_flap_spans(flap_r, static_obj, bands, +1.0, cap_cuts=cap_cuts)
        print(f"[{aircraft}] cut_flap_spans {bands}: moved=({ml},{mr}) caps=({cl},{cr})")

    # 2. Underwing flap track / hinge fairings bisected at local flap hinge plane
    fairing_specs: dict[str, tuple[list[float], float]] = {
        "ar234-b2": ([1.35, 2.65, 3.95], -0.020),
        "b24j": ([2.10, 4.55, 6.65, 8.90], -0.020),
        "bf110-g4": ([3.85], -0.020),
        "halifax-b3": ([1.95, 5.25, 6.50, 9.15], -0.020),
        "he111-h16": ([4.25], -0.020),
        "lancaster-b1": ([2.15, 4.95, 6.20, 8.55], -0.020),
        # P-38J Fowler flap nose leads the hinge axis by ~7 cm (line_is_axis=True), so cut aft of axis
        "p38j": ([1.55, 3.25, 4.15], -0.105),
    }
    if aircraft in fairing_specs:
        fxs, y_off = fairing_specs[aircraft]
        moved = split_fairings_at_hinge(static_obj, flap_l, flap_r, fxs, y_offset=y_off)
        print(f"[{aircraft}] split_fairings_at_hinge {fxs} (y_off={y_off}): moved={moved} faces")

    # 3. Root fairing trim
    if aircraft == "c47":
        d = trim_c47_wing_root_fairing(static_obj, flap_l)
        print(f"[c47] trim_c47_wing_root_fairing: remapped {d} verts (watertight)")

    # 4. Bf 110 underwing coolant radiator bath shifted cleanly ahead of 0.78c flap hinge (idempotent)
    if aircraft == "bf110-g4":
        y_le_rad, _ = _flap_hinge_y_at_x(flap_l, -3.72)
        hot_obj = bpy.data.objects.get("ExteriorHotSteel")
        needs_rad_shift = False
        if hot_obj is not None and hot_obj.type == "MESH":
            hmw = hot_obj.matrix_world
            hot_ys = [(hmw @ v.co).y for v in hot_obj.data.vertices if 3.45 <= abs((hmw @ v.co).x) <= 3.98]
            needs_rad_shift = bool(hot_ys and min(hot_ys) < y_le_rad - 0.05)
        if needs_rad_shift:
            dy = 0.28
            z_old = _wing_lower_z(static_obj, -3.72, -0.23)
            z_new = _wing_lower_z(static_obj, -3.72, -0.23 + dy)
            dz = (z_new - z_old) if (z_old is not None and z_new is not None) else 0.0
            delta = Vector((0.0, dy, dz))
            rad_objs = (
                "ExteriorStatic",
                "ExteriorHotSteel",
                "ExteriorChrome",
                "ExteriorExhaustBore",
                "ExteriorMetalHub",
                "ExteriorMetalStrut",
                "ExteriorRadiatorCore",
            )
            moved_v = 0
            for oname in rad_objs:
                obj = bpy.data.objects.get(oname)
                if obj is None or obj.type != "MESH":
                    continue

                def _is_rad(faces: list[bmesh.types.BMFace], bmin: Vector, bmax: Vector, _nm: str = oname) -> bool:
                    cx = 0.5 * (bmin.x + bmax.x)
                    if not (3.45 <= abs(cx) <= 3.95 and (bmax.x - bmin.x) <= 0.68):
                        return False
                    if _nm == "ExteriorStatic":
                        return (bmax.x - bmin.x) >= 0.35 and bmin.y >= -1.00 and bmax.y <= 0.45
                    return bmin.y >= -1.05 and bmax.y <= 0.45

                moved_v += shift_islands_in_obj(obj, _is_rad, delta)
            print(f"[bf110-g4] shifted underwing radiators by dy={dy:+.3f}, dz={dz:+.4f}: {moved_v} verts")

    # 5. Fw 190 A-8 & D-9 port MoraneWhip antenna moved onto fixed wing box ahead of FlapL (idempotent)
    if aircraft in ("fw190-a8", "fw190-d9"):
        hw = bpy.data.objects.get("ExteriorHardware")
        if hw is not None and hw.type == "MESH":
            y_le, _ = _flap_hinge_y_at_x(flap_l, -2.42)
            dy = 0.36
            y_old_top = 0.42 if aircraft == "fw190-a8" else 0.20
            z_old = _wing_lower_z(static_obj, -2.42, y_old_top)
            z_new = _wing_lower_z(static_obj, -2.42, y_old_top + dy)
            dz = (z_new - z_old) if (z_old is not None and z_new is not None) else 0.0
            mv = shift_islands_in_obj(
                hw,
                lambda faces, bmin, bmax: (
                    len(faces) <= 24
                    and -2.48 <= bmin.x
                    and bmax.x <= -2.36
                    and bmin.z < -0.15
                    and bmin.y < y_le + 0.02
                ),
                Vector((0.0, dy, dz)),
            )
            print(f"[{aircraft}] shifted MoraneWhip by dy={dy:+.3f}, dz={dz:+.4f} (y_le={y_le:+.3f}): {mv} verts")


def _export_shipped(aircraft: str, glb_path: str) -> None:
    """Export GLB matching the aircraft builder's exact glTF export settings."""
    import aircraft_common
    from wave3_builder_lib import export_aircraft_glb

    builder_path = os.path.join(BLENDER_DIR, BUILDER_NAME_MAP[aircraft])
    source = open(builder_path, encoding="utf-8").read()
    if "export_aircraft_glb(OUT_GLB)" in source or "export_aircraft_glb(" in source:
        export_aircraft_glb(glb_path)
        return
    objects = [o for o in bpy.data.objects if o.type in ("MESH", "EMPTY")]
    for o in objects:
        if o.type == "MESH" and "_PART_ID" in o.data.attributes:
            o.data.attributes.remove(o.data.attributes["_PART_ID"])
    aircraft_common.select_only(objects)
    aircraft_common._export_gltf(glb_path, "EXPORT")


def repair_shipped(aircraft: str, dry_run: bool = False) -> None:
    blend = os.path.join(ROOT, "art/aircraft", aircraft, f"{aircraft}.blend")
    glb = os.path.join(ROOT, "game/assets/aircraft", aircraft, "model", f"{aircraft}_lod0.glb")
    bpy.ops.wm.open_mainfile(filepath=blend)
    for img in bpy.data.images:
        if img.source == "FILE" and not img.packed_file and not os.path.exists(bpy.path.abspath(img.filepath)):
            path = os.path.join(os.path.dirname(glb), "textures", os.path.basename(img.filepath))
            if not os.path.exists(path):
                raise FileNotFoundError(f"{aircraft}: missing texture {path}")
            img.filepath = bpy.path.relpath(path)
            img.reload()
    repair_scene(aircraft)
    if not dry_run:
        bpy.ops.wm.save_mainfile()
        _export_shipped(aircraft, glb)


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("aircraft", nargs="*", help="aircraft id(s) to repair")
    parser.add_argument("--all", action="store_true", help="repair all 15 affected aircraft")
    parser.add_argument("--dry-run", action="store_true", help="run geometry ops without saving/exporting")
    args = parser.parse_args(argv)

    targets = list(ALL_TARGETS) if args.all else list(args.aircraft)
    if not targets:
        raise SystemExit("Pass --all or one or more aircraft IDs")
    for aid in targets:
        if aid not in BUILDER_NAME_MAP:
            raise SystemExit(f"Unknown target aircraft: {aid}")
        repair_shipped(aid, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
