"""Build the photoreal Polikarpov Po-2 (U-2VS "Night Witches") exterior from the CC0 mgg8 base mesh.

100% original pipeline, procedural exterior details (3-panel U-2VS open-cockpit
windscreen, aft-facing rear observer scarf ring + 7.62 mm ShKAS mount), and 4K PBR
textures (Protected ADR-0015; base airframe geometry adapted from CC0 1.0 Public
Domain mesh by `mgg8` / "airmuseums", Sketchfab `e0e5b6f650ef498e8dde1b8a5d3b8f0b`,
SHA-256 `1ac159f5c16eabdb`).

Strips 100% of bundled source materials, textures, UVs, all floating 3D star/number/
propeller-logo decal polygons, and the raw forward-stowed rear MG BEFORE skinning.

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python-exit-code 1 --python tools/blender/build_po2.py

Fast geometry-only test (skips 4K texture bakes):
    AIRCRAFT_FAST=1 flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python-exit-code 1 --python tools/blender/build_po2.py

Outputs:
    game/assets/aircraft/po2/model/po2_lod0.glb
    art/aircraft/po2/po2.blend
"""

from __future__ import annotations

import argparse
import math
import os
import shutil
import subprocess
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from aircraft_common import (  # noqa: E402
    attach_occlusion,
    box,
    collection_objects,
    cylinder,
    cylinder_between,
    export_glb,
    image_material,
    join_meshes,
    material,
    mesh_object,
    new_collection,
    reset_scene,
    tube_from_points,
    uv_unwrap_all,
)
from aircraft_paint import (  # noqa: E402
    atlas_unwrap,
    bake_atlas_ao,
    textured_objects,
)

# ---------------------------------------------------------------------------
# Authoritative Polikarpov Po-2 (U-2VS) dimensions & frame constants
# ---------------------------------------------------------------------------

AIRCRAFT_ID = "po2"
SPAN = 11.40
LENGTH = 8.17

DEFAULT_SOURCE_GLB = os.path.expanduser(
    "~/.cache/iron-skies/sketchfab-eastern-front-20261225/polikarpov_po-2.glb"
)

# Raw mgg8 GLB faces -Y pitched nose-up 13.11 deg on Y=0 ground plane.
# Leveling by Rz(180 deg) then Rx(-13.11 deg) and shifting by SHIFT puts CoG at (0,0,0),
# nose (+Y) at +2.431 m, rudder TE at -5.747 m (8.179 m length), span +/-5.686 m (11.372 m),
# M-11D thrust axis at Z = +0.004 m, main wheel bottoms at Z = -1.669 m (x = +/-0.835, y = +0.527),
# tail skid bottom at Z = -0.513 m (y = -4.479 m -> exact 13.00 deg 3-point stance!).
MGG8_PITCH_DEG = 13.11
SHIFT = Vector((0.0, -2.00, -1.10))
THRUST_Z = 0.004

# Fuselage cutaway slice planes (Blender Y) enclosing both tandem open cockpits
FUSELAGE_CUT_FRONT_Y = 0.40
FUSELAGE_CUT_REAR_Y = -1.20

# Front pilot 3-panel open-cockpit wrap windscreen (exact match to build_po2_cockpit.py!)
# Center flat/raked front triplex pane + angled port/starboard wrap wings.
WS_BOT_Z = 0.562
WS_TOP_Z = 0.816
WS_CTR_HW_BOT = 0.128
WS_CTR_HW_TOP = 0.114
WS_CTR_Y_BOT = 0.432
WS_CTR_Y_TOP = 0.312
WS_SIDE_HW_BOT = 0.232
WS_SIDE_HW_TOP = 0.205
WS_SIDE_Y_BOT = 0.258
WS_SIDE_Y_TOP = 0.185

# Rear observer/gunner scarf ring & 7.62 mm ShKAS pivot (Blender frame; Sim Body [-1.06, 0.0, -0.72])
REAR_GUN_PIVOT_BL = Vector((0.0, -1.060, 0.720))
REAR_GUN_START_EL_DEG = 22.0  # Clear of vertical tail fin (+22 deg aft-up)


# ---------------------------------------------------------------------------
# Geometry & island utilities
# ---------------------------------------------------------------------------


def empty(name: str, location, collection) -> bpy.types.Object:
    obj = bpy.data.objects.new(name, None)
    collection.objects.link(obj)
    obj.empty_display_type = "PLAIN_AXES"
    obj.empty_display_size = 0.16
    obj.location = location
    return obj


def parent_keep(child: bpy.types.Object, parent: bpy.types.Object) -> None:
    bpy.context.view_layer.update()
    child.parent = parent
    child.matrix_parent_inverse = parent.matrix_world.inverted()


def ensure_outward_winding(bm: bmesh.types.BMesh) -> None:
    """Orient every manifold connected shell independently so outward normals
    never flip across mirrored wing-root T-junctions or non-manifold seams."""
    bm.faces.ensure_lookup_table()
    visited: set[int] = set()
    for seed in bm.faces:
        if seed.index in visited:
            continue
        comp: list[bmesh.types.BMFace] = []
        stack = [seed]
        visited.add(seed.index)
        while stack:
            f = stack.pop()
            comp.append(f)
            for e in f.edges:
                if len(e.link_faces) != 2:
                    continue
                for nf in e.link_faces:
                    if nf.index not in visited:
                        visited.add(nf.index)
                        stack.append(nf)
        if not comp:
            continue
        bmesh.ops.recalc_face_normals(bm, faces=comp)
        bm.normal_update()
        # Check outward flux relative to component centroid (robust for both closed & thin open shells)
        area_sum = 0.0
        ctr = Vector((0.0, 0.0, 0.0))
        for f in comp:
            a = f.calc_area()
            ctr += f.calc_center_median() * a
            area_sum += a
        if area_sum <= 1e-10:
            continue
        ctr /= area_sum
        flux = 0.0
        for f in comp:
            flux += (f.calc_center_median() - ctr).dot(f.normal) * f.calc_area()
        if flux < -1e-6:
            bmesh.ops.reverse_faces(bm, faces=comp)
    bm.normal_update()


def extract_islands(obj: bpy.types.Object, weld_dist: float = 0.0005) -> list[dict]:
    """Return welded connected-component islands of *obj* in world space."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    if weld_dist > 0.0:
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld_dist)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    visited: set[int] = set()
    islands: list[dict] = []
    for f0 in bm.faces:
        if f0.index in visited:
            continue
        stack = [f0]
        visited.add(f0.index)
        comp_f: list[bmesh.types.BMFace] = []
        while stack:
            cur = stack.pop()
            comp_f.append(cur)
            for e in cur.edges:
                for lf in e.link_faces:
                    if lf.index not in visited:
                        visited.add(lf.index)
                        stack.append(lf)

        comp_v_map: dict[int, int] = {}
        coords: list[Vector] = []
        faces: list[tuple[int, ...]] = []
        for fc in comp_f:
            f_idx = []
            for v in fc.verts:
                ni = comp_v_map.get(v.index)
                if ni is None:
                    ni = len(coords)
                    comp_v_map[v.index] = ni
                    coords.append(v.co.copy())
                f_idx.append(ni)
            faces.append(tuple(f_idx))

        lo = Vector((min(p.x for p in coords), min(p.y for p in coords), min(p.z for p in coords)))
        hi = Vector((max(p.x for p in coords), max(p.y for p in coords), max(p.z for p in coords)))
        islands.append({
            "coords": coords,
            "faces": faces,
            "min": lo,
            "max": hi,
            "size": hi - lo,
            "ctr": 0.5 * (lo + hi),
            "n_faces": len(faces),
        })

    bm.free()
    islands.sort(key=lambda d: -d["n_faces"])
    return islands


def make_mesh_from_islands(
    name: str,
    island_list: list[dict],
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
    pivot: Vector | None = None,
    decimate_ratio: float = 1.0,
    smooth: bool = True,
    split_angle_deg: float = 42.0,
    weld_dist: float = 0.0012,
    recalc_normals: bool = True,
) -> bpy.types.Object:
    """Create a clean Blender mesh from islands with optional decimation & outward normals."""
    piv = Vector(pivot) if pivot is not None else Vector((0.0, 0.0, 0.0))
    verts: list[tuple[float, float, float]] = []
    faces: list[tuple[int, ...]] = []
    offset = 0
    for isl in island_list:
        for p in isl["coords"]:
            verts.append((p.x - piv.x, p.y - piv.y, p.z - piv.z))
        for f in isl["faces"]:
            faces.append(tuple(i + offset for i in f))
        offset += len(isl["coords"])

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()

    bm = bmesh.new()
    bm.from_mesh(mesh)
    if weld_dist > 0.0:
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld_dist)
    degen = [f for f in bm.faces if f.calc_area() < 1e-8]
    if degen:
        bmesh.ops.delete(bm, geom=degen, context="FACES")
    if recalc_normals:
        ensure_outward_winding(bm)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    obj.location = piv
    obj.data.materials.append(mat)

    if smooth:
        for poly in obj.data.polygons:
            poly.use_smooth = True

    if 0.01 < decimate_ratio < 0.995 and len(obj.data.polygons) > 40:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        mod = obj.modifiers.new("Decimate", "DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = decimate_ratio
        mod.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=mod.name)

    if smooth and split_angle_deg < 179.0 and len(obj.data.polygons) > 0:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        es = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        es.use_edge_angle = True
        es.split_angle = math.radians(split_angle_deg)
        es.use_edge_sharp = False
        bpy.ops.object.modifier_apply(modifier=es.name)

    return obj


def bisect_y_segment(
    src_obj: bpy.types.Object,
    ref_obj: bpy.types.Object | None,
    name: str,
    y_min: float | None,
    y_max: float | None,
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
) -> bpy.types.Object:
    """Slice *src_obj* cleanly to y in [y_min, y_max] with transferred smooth seam normals."""
    dup = src_obj.copy()
    dup.data = src_obj.data.copy()
    dup.name = name
    collection.objects.link(dup)

    bm = bmesh.new()
    bm.from_mesh(dup.data)
    mw = dup.matrix_world
    mwi = mw.inverted()
    bm.transform(mw)

    if y_min is not None:
        geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
        bmesh.ops.bisect_plane(
            bm, geom=geom, dist=1e-5,
            plane_co=(0.0, y_min, 0.0), plane_no=(0.0, 1.0, 0.0),
            clear_inner=True, clear_outer=False,
        )
    if y_max is not None:
        geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
        bmesh.ops.bisect_plane(
            bm, geom=geom, dist=1e-5,
            plane_co=(0.0, y_max, 0.0), plane_no=(0.0, 1.0, 0.0),
            clear_inner=False, clear_outer=True,
        )

    degen = [f for f in bm.faces if f.calc_area() < 1e-8]
    if degen:
        bmesh.ops.delete(bm, geom=degen, context="FACES")
    orphan = [v for v in bm.verts if not v.link_faces]
    if orphan:
        bmesh.ops.delete(bm, geom=orphan, context="VERTS")
    bm.transform(mwi)
    bm.to_mesh(dup.data)
    bm.free()
    dup.data.update()

    dup.data.materials.clear()
    dup.data.materials.append(mat)
    for poly in dup.data.polygons:
        poly.use_smooth = True

    if ref_obj is not None and len(dup.data.polygons) > 0:
        bpy.ops.object.select_all(action="DESELECT")
        dup.select_set(True)
        bpy.context.view_layer.objects.active = dup
        dt = dup.modifiers.new("SmoothSeam", "DATA_TRANSFER")
        dt.object = ref_obj
        dt.use_loop_data = True
        dt.data_types_loops = {"CUSTOM_NORMAL"}
        dt.loop_mapping = "POLYINTERP_NEAREST"
        bpy.ops.object.modifier_apply(modifier=dt.name)

    return dup


def fit_control_surface_hinge(isls: list[dict]) -> tuple[Vector, Vector]:
    """Fit straight leading-edge hinge pivot and unit axis (+X) for an aileron/elevator."""
    pts = [p for isl in isls for p in isl["coords"]]
    xs = sorted(abs(p.x) for p in pts)
    sgn = 1.0 if (sum(p.x for p in pts) / len(pts)) >= 0.0 else -1.0
    x0, x1 = sgn * xs[int(0.06 * len(xs))], sgn * xs[int(0.94 * len(xs))]
    ends = []
    for xq in (x0, x1):
        band = [p for p in pts if abs(p.x - xq) < 0.12]
        if not band:
            band = [p for p in pts if abs(p.x - xq) < 0.25]
        y_max = max(p.y for p in band)
        # Leading-edge nose center (slightly aft of very tip for circular nose radius)
        nose = [p for p in band if p.y >= y_max - 0.045]
        cx = sum(p.x for p in nose) / len(nose)
        cy = y_max - 0.015
        cz = 0.5 * (max(p.z for p in nose) + min(p.z for p in nose))
        ends.append(Vector((cx, cy, cz)))
    d = (ends[1] - ends[0]).normalized()
    if d.x < 0.0:
        d = -d
    return 0.5 * (ends[0] + ends[1]), d


def _monotone_interp(pts: list[tuple[float, float]], x: float) -> float:
    """Fritsch-Carlson monotone cubic Hermite interpolation through sorted (x, y) pairs."""
    n = len(pts)
    if x <= pts[0][0]:
        return pts[0][1]
    if x >= pts[-1][0]:
        return pts[-1][1]
    dt = [pts[i + 1][0] - pts[i][0] for i in range(n - 1)]
    m = [(pts[i + 1][1] - pts[i][1]) / dt[i] for i in range(n - 1)]
    slope = [0.0] * n
    slope[0] = m[0]
    slope[-1] = m[-1]
    for i in range(1, n - 1):
        if m[i - 1] * m[i] > 0.0:
            slope[i] = 2.0 / (1.0 / m[i - 1] + 1.0 / m[i])
    lo, hi = 0, n - 2
    while lo < hi:
        mid = (lo + hi) // 2
        if pts[mid + 1][0] < x:
            lo = mid + 1
        else:
            hi = mid
    i = lo
    h = dt[i]
    u = (x - pts[i][0]) / h
    u2 = u * u
    u3 = u2 * u
    return (
        (2.0 * u3 - 3.0 * u2 + 1.0) * pts[i][1]
        + (u3 - 2.0 * u2 + u) * h * slope[i]
        + (-2.0 * u3 + 3.0 * u2) * pts[i + 1][1]
        + (u3 - u2) * h * slope[i + 1]
    )


def _set_part_tag(obj: bpy.types.Object, tag_id: int) -> None:
    """Stamp exact per-corner part_tag before joining sub-meshes into ExteriorStatic."""
    col_attr = obj.data.color_attributes.get("part_tag")
    if col_attr is None:
        col_attr = obj.data.color_attributes.new(name="part_tag", type="FLOAT_COLOR", domain="CORNER")
    val = (tag_id / 10.0, 1.0, 0.0, 1.0)
    for d in col_attr.data:
        d.color = val


def _loft_closed_rings(
    name: str,
    rings: list[list[tuple[float, float, float]]],
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
    pivot: Vector | None = None,
    split_angle_deg: float = 42.0,
    cap_start: bool = True,
    cap_end: bool = True,
) -> bpy.types.Object:
    """Build a watertight, outward-wound lofted mesh from equal-length closed vertex rings."""
    piv = Vector(pivot) if pivot is not None else Vector((0.0, 0.0, 0.0))
    n_ring = len(rings[0])
    verts: list[tuple[float, float, float]] = []
    for ring in rings:
        for p in ring:
            verts.append((p[0] - piv.x, p[1] - piv.y, p[2] - piv.z))
    faces: list[tuple[int, ...]] = []
    for r in range(len(rings) - 1):
        a0 = r * n_ring
        b0 = (r + 1) * n_ring
        for k in range(n_ring):
            kn = (k + 1) % n_ring
            faces.append((a0 + k, a0 + kn, b0 + kn, b0 + k))
    if cap_start:
        c_idx = len(verts)
        sx = sum(p[0] for p in rings[0]) / n_ring - piv.x
        sy = sum(p[1] for p in rings[0]) / n_ring - piv.y
        sz = sum(p[2] for p in rings[0]) / n_ring - piv.z
        verts.append((sx, sy, sz))
        for k in range(n_ring):
            kn = (k + 1) % n_ring
            faces.append((c_idx, kn, k))
    if cap_end:
        c_idx = len(verts)
        base = (len(rings) - 1) * n_ring
        ex = sum(p[0] for p in rings[-1]) / n_ring - piv.x
        ey = sum(p[1] for p in rings[-1]) / n_ring - piv.y
        ez = sum(p[2] for p in rings[-1]) / n_ring - piv.z
        verts.append((ex, ey, ez))
        for k in range(n_ring):
            kn = (k + 1) % n_ring
            faces.append((c_idx, base + k, base + kn))

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()

    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    degen = [f for f in bm.faces if f.calc_area() < 1e-9]
    if degen:
        bmesh.ops.delete(bm, geom=degen, context="FACES")
    ensure_outward_winding(bm)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    obj.location = piv
    obj.data.materials.append(mat)
    for poly in obj.data.polygons:
        poly.use_smooth = True
    if split_angle_deg < 179.0 and len(obj.data.polygons) > 0:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        es = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        es.use_edge_angle = True
        es.split_angle = math.radians(split_angle_deg)
        es.use_edge_sharp = False
        bpy.ops.object.modifier_apply(modifier=es.name)
    return obj


def _airfoil_ring_yz(
    y_fwd: float,
    y_aft: float,
    z: float,
    half_t: float,
    n_side: int = 12,
    blunt_te: float = 0.0,
    d_nose: bool = False,
) -> list[tuple[float, float, float]]:
    """Return a closed (x, y, z) symmetrical airfoil section ring at height *z*."""
    chord = max(y_fwd - y_aft, 0.008)
    us = [0.5 * (1.0 - math.cos(math.pi * i / n_side)) for i in range(n_side + 1)]
    pts: list[tuple[float, float, float]] = []

    def thick(u: float) -> float:
        if d_nose:
            # Semicircular leading D-nose over first 10% chord, linear taper to trailing edge
            nose_u = min(0.14, max(0.05, half_t / max(chord, 0.05)))
            if u < nose_u:
                t = max(0.0, 1.0 - ((nose_u - u) / nose_u) ** 2)
                return half_t * math.sqrt(t)
            s = (u - nose_u) / max(1.0 - nose_u, 1e-5)
            return half_t * (1.0 - s * (1.0 - blunt_te))
        # Classic streamlined symmetric section (NACA-style)
        base = 2.60 * (0.2969 * math.sqrt(max(u, 0.0)) - 0.1260 * u - 0.3516 * u * u + 0.2843 * u * u * u - 0.1015 * u ** 4)
        base = max(0.0, min(base, 1.05))
        if blunt_te > 0.0:
            # Smoothly swell rear half to flat sternpost width blunt_te * half_t
            w = max(0.0, min(1.0, (u - 0.35) / 0.65))
            w = w * w * (3.0 - 2.0 * w)
            base = base * (1.0 - w) + blunt_te * w
        return half_t * base

    # Starboard (+x) from LE to TE
    for u in us:
        y = y_fwd - u * chord
        x = thick(u)
        pts.append((x, y, z))
    # Port (-x) from TE back to LE (skipping duplicate LE/TE poles if sharp; keep tiny offset if blunt)
    for u in reversed(us[1:-1]):
        y = y_fwd - u * chord
        x = -thick(u)
        pts.append((x, y, z))
    if blunt_te > 0.05:
        # Insert crisp TE port corner before returning along port flank
        pts.insert(n_side + 1, (-thick(1.0), y_aft, z))
    return pts


def build_po2_fin(
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
) -> bpy.types.Object:
    """Clean watertight Polikarpov Po-2 vertical fin matching 1946 manual Rys. 18c."""
    fin_le = [
        (0.350, -3.500),
        (0.430, -3.600),
        (0.570, -3.790),
        (0.720, -4.000),
        (0.750, -4.050),
        (0.890, -4.265),
        (1.010, -4.450),
        (1.050, -4.510),
        (1.135, -4.640),
        (1.170, -4.695),
        (1.182, -4.715),
    ]
    y_stern = -4.918
    z_levels = [
        0.350, 0.420, 0.500, 0.590, 0.680, 0.760, 0.850, 0.940,
        1.020, 1.090, 1.140, 1.164, 1.174, 1.180, 1.182,
    ]
    rings = []
    for z in z_levels:
        y_fwd = _monotone_interp(fin_le, z)
        # Smooth linear thickness taper from base (40 mm) to top (24 mm), then rounded top cap
        t_frac = max(0.0, min(1.0, (z - 0.36) / (1.158 - 0.36)))
        ht = 0.040 * (1.0 - t_frac) + 0.024 * t_frac
        if z > 1.158:
            cap_s = max(0.0, min(1.0, (z - 1.158) / (1.183 - 1.158)))
            ht *= math.sqrt(max(1.0 - cap_s * cap_s, 0.02))
        rings.append(_airfoil_ring_yz(y_fwd, y_stern, z, ht, n_side=12, blunt_te=0.68, d_nose=False))
    obj = _loft_closed_rings("Fin", rings, collection, mat, split_angle_deg=44.0)
    _set_part_tag(obj, 3)
    return obj


def _rudder_ring_yz(
    y_fwd: float,
    y_hinge: float,
    y_aft: float,
    z: float,
    half_t: float,
    n_fwd: int = 8,
    n_aft: int = 12,
    blunt_te: float = 0.06,
) -> list[tuple[float, float, float]]:
    """Closed symmetrical rudder ring whose aft thickness (y <= y_hinge) is C1-continuous across the horn shelf."""
    # Fixed hinge spar location y_spar behind y_hinge so the aft sheet has ZERO horizontal crease at Z = 1.022;
    # near the rounded top crown (where y_fwd sweeps behind y_hinge), track smoothly inside (y_aft, y_fwd).
    chord_tot = max(y_fwd - y_aft, 0.016)
    y_spar = min(y_hinge - 0.032, y_fwd - min(0.024, 0.35 * chord_tot))
    y_spar = max(y_spar, y_aft + 0.40 * chord_tot)
    chord_aft = max(y_spar - y_aft, 0.006)
    chord_fwd = max(y_fwd - y_spar, 0.006)

    # Forward half: from y_fwd back to y_spar (n_fwd segments, cosine-clustered at nose)
    ys_fwd = [
        y_fwd - chord_fwd * (1.0 - math.cos(0.5 * math.pi * i / n_fwd))
        for i in range(n_fwd)
    ]
    # Aft half: from y_spar back to y_aft (n_aft segments)
    ys_aft = [
        y_spar - chord_aft * (i / n_aft)
        for i in range(n_aft + 1)
    ]
    ys_all = ys_fwd + ys_aft

    def thick_at_y(y: float) -> float:
        if y >= y_spar:
            # Elliptical/semicircular nose rounding smoothly from 0 at y_fwd to half_t at y_spar
            u = max(0.0, min(1.0, (y - y_spar) / chord_fwd))
            return half_t * math.sqrt(max(0.0, 1.0 - u * u))
        # Smooth taut doped-linen taper from half_t at y_spar to blunt_te * half_t at y_aft
        s = max(0.0, min(1.0, (y_spar - y) / chord_aft))
        return half_t * ((1.0 - s) * (1.0 - 0.12 * s) * (1.0 - blunt_te) + blunt_te)

    pts: list[tuple[float, float, float]] = []
    for y in ys_all:
        pts.append((thick_at_y(y), y, z))
    pts.append((-thick_at_y(ys_all[-1]), ys_all[-1], z))
    for y in reversed(ys_all[1:-1]):
        pts.append((-thick_at_y(y), y, z))
    return pts


def build_po2_rudder(
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
    pivot: Vector,
) -> bpy.types.Object:
    """Clean watertight horn-balanced Po-2 rudder matching 1946 manual Rys. 18c silhouette & hinge pivot."""
    rud_aft = [
        (-0.118, -4.960), (-0.115, -5.005), (-0.095, -5.110), (-0.045, -5.240),
        (0.045, -5.400), (0.160, -5.545), (0.280, -5.645), (0.400, -5.705),
        (0.600, -5.736), (0.800, -5.740), (1.020, -5.720), (1.200, -5.675),
        (1.380, -5.580), (1.520, -5.485), (1.620, -5.405), (1.675, -5.350),
        (1.730, -5.270), (1.758, -5.200), (1.766, -5.135),
    ]
    rud_horn_fwd = [
        (1.192, -4.710), (1.260, -4.718), (1.360, -4.738), (1.460, -4.764),
        (1.560, -4.800), (1.660, -4.850), (1.715, -4.918), (1.748, -4.990),
        (1.762, -5.060), (1.766, -5.120),
    ]
    y_hinge = -4.925
    z_levels = [
        -0.1175, -0.114, -0.105, -0.085, -0.055, -0.010, 0.045, 0.115,
        0.200, 0.300, 0.420, 0.560, 0.700, 0.850, 1.000, 1.130, 1.178, 1.188,
        1.192, 1.196, 1.204, 1.218, 1.260, 1.330, 1.410, 1.495, 1.575,
        1.640, 1.690, 1.725, 1.748, 1.760, 1.765,
    ]
    rings = []
    for z in z_levels:
        y_aft = _monotone_interp(rud_aft, z)
        if z <= 1.188:
            y_fwd = y_hinge
        elif z < 1.214:
            # Smoothly rounded horn bottom shelf clearing the fin top (Z = 1.182) by 10 mm
            s = (z - 1.188) / (1.214 - 1.188)
            s = math.sqrt(max(0.0, 1.0 - (1.0 - s) ** 2))
            y_h = _monotone_interp(rud_horn_fwd, 1.214)
            y_fwd = y_hinge * (1.0 - s) + y_h * s
        else:
            y_fwd = _monotone_interp(rud_horn_fwd, z)

        # Smooth thickness envelope: max 39 mm at mid-body, smoothly rounding at bottom & top rims
        ht = 0.039
        if z < 0.08:
            s = max(0.0, min(1.0, (z - (-0.118)) / (0.08 - (-0.118))))
            ht *= math.sqrt(max(s, 0.015))
        elif z > 1.32:
            s = max(0.0, min(1.0, (1.766 - z) / (1.766 - 1.32)))
            ht *= math.sqrt(max(s, 0.015))
        chord = max(y_fwd - y_aft, 0.015)
        ht = min(ht, 0.18 * chord)

        rings.append(_rudder_ring_yz(y_fwd, y_hinge, y_aft, z, ht, n_fwd=8, n_aft=12, blunt_te=0.06))

    obj = _loft_closed_rings("Rudder", rings, collection, mat, pivot=pivot, split_angle_deg=55.0)
    _set_part_tag(obj, 3)
    return obj


def _airfoil_ring_xz(
    x: float,
    y_fwd: float,
    y_aft: float,
    z_mid: float,
    half_t: float,
    n_side: int = 12,
    blunt_te: float = 0.0,
    d_nose: bool = False,
) -> list[tuple[float, float, float]]:
    """Return a closed (x, y, z) symmetrical horizontal-tail airfoil section ring at span *x*."""
    chord = max(y_fwd - y_aft, 0.008)
    us = [0.5 * (1.0 - math.cos(math.pi * i / n_side)) for i in range(n_side + 1)]

    def thick(u: float) -> float:
        if d_nose:
            nose_u = min(0.16, max(0.06, half_t / max(chord, 0.04)))
            if u < nose_u:
                t = max(0.0, 1.0 - ((nose_u - u) / nose_u) ** 2)
                return half_t * math.sqrt(t)
            s = (u - nose_u) / max(1.0 - nose_u, 1e-5)
            return half_t * (1.0 - s * (1.0 - blunt_te))
        base = 2.60 * (0.2969 * math.sqrt(max(u, 0.0)) - 0.1260 * u - 0.3516 * u * u + 0.2843 * u * u * u - 0.1015 * u ** 4)
        base = max(0.0, min(base, 1.05))
        if blunt_te > 0.0:
            w = max(0.0, min(1.0, (u - 0.35) / 0.65))
            w = w * w * (3.0 - 2.0 * w)
            base = base * (1.0 - w) + blunt_te * w
        return half_t * base

    pts: list[tuple[float, float, float]] = []
    for u in us:
        pts.append((x, y_fwd - u * chord, z_mid + thick(u)))
    if blunt_te > 0.05:
        pts.append((x, y_aft, z_mid - thick(1.0)))
    for u in reversed(us[1:-1]):
        pts.append((x, y_fwd - u * chord, z_mid - thick(u)))
    return pts


def build_po2_tailplane(
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
) -> bpy.types.Object:
    """Clean watertight Po-2 tailplane + sealed center deck fairing closing the under-tail cutout."""
    tp_le = [
        (0.000, -4.070), (1.250, -4.070), (1.500, -4.095), (1.750, -4.152),
        (1.950, -4.230), (2.100, -4.328), (2.220, -4.438), (2.305, -4.552),
        (2.350, -4.660), (2.366, -4.800),
    ]
    y_hinge = -4.800
    z_mid = 0.355
    half_xs = [
        0.000, 0.055, 0.120, 0.250, 0.450, 0.700, 1.000, 1.300, 1.550,
        1.780, 1.960, 2.100, 2.200, 2.275, 2.325, 2.352, 2.365,
    ]
    xs = [-x for x in reversed(half_xs[1:])] + half_xs
    rings = []
    for x in xs:
        ax = abs(x)
        y_fwd = _monotone_interp(tp_le, ax)
        t_frac = min(ax / 2.25, 1.0)
        ht = 0.046 * (1.0 - t_frac) + 0.025 * t_frac
        if ax > 2.15:
            s = max(0.0, min(1.0, (2.366 - ax) / (2.366 - 2.15)))
            ht *= math.sqrt(max(s, 0.02))
        chord = max(y_fwd - y_hinge, 0.015)
        ht = min(ht, 0.22 * chord)
        rings.append(_airfoil_ring_xz(x, y_fwd, y_hinge, z_mid, ht, n_side=12, blunt_te=0.72, d_nose=False))
    tp_obj = _loft_closed_rings("TailplaneMain", rings, collection, mat, split_angle_deg=44.0)

    # Sealed center fuselage-to-tailplane root fairing bridging Y = -4.15 .. -4.922 cleanly between
    # FuselageRear top (Z = 0.360) and the tailplane/elevator root plane (Z = 0.355), tucked strictly
    # inside TailplaneMain forward of Y = -4.80 and inside |X| <= 0.062 aft of Y = -4.78 (clear of ElevatorL/R).
    deck_ys = [-4.150, -4.400, -4.650, -4.790, -4.860, -4.922]
    deck_rings = []
    for y in deck_ys:
        if y >= -4.790:
            s = (y - (-4.790)) / (-4.150 - (-4.790))
            hw = 0.060 + 0.022 * s
            z_bot = 0.275 + 0.020 * s
            z_top = 0.360 + 0.004 * s
        else:
            s = (-4.790 - y) / (-4.790 - (-4.922))
            hw = 0.060 * (1.0 - s) + 0.048 * s
            z_bot = 0.275 * (1.0 - s) + 0.260 * s
            z_top = 0.360 * (1.0 - s) + 0.350 * s
        deck_rings.append([
            (-hw, y, z_bot),
            (-hw, y, z_top - 0.012),
            (-hw * 0.60, y, z_top),
            (hw * 0.60, y, z_top),
            (hw, y, z_top - 0.012),
            (hw, y, z_bot),
        ])
    deck_obj = _loft_closed_rings("TailplaneRootDeck", deck_rings, collection, mat, split_angle_deg=44.0)
    joined = join_meshes("Tailplane", [tp_obj, deck_obj], collection)
    _set_part_tag(joined, 2)
    return joined


def build_po2_elevator(
    name: str,
    side_sign: float,
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
    pivot: Vector,
) -> bpy.types.Object:
    """Clean watertight Po-2 split elevator with semicircular D-nose on the runtime hinge axis."""
    el_te = [
        (0.072, -4.825), (0.150, -5.020), (0.260, -5.225), (0.380, -5.360),
        (0.450, -5.379), (0.900, -5.370), (1.350, -5.348), (1.650, -5.308),
        (1.880, -5.242), (2.060, -5.146), (2.200, -5.035), (2.300, -4.925),
        (2.348, -4.845), (2.360, -4.808),
    ]
    y_fwd = -4.808
    z_mid = 0.3550
    abs_xs = [
        0.072, 0.090, 0.130, 0.190, 0.270, 0.350, 0.420, 0.500, 0.700, 0.950,
        1.200, 1.450, 1.680, 1.880, 2.040, 2.160, 2.250, 2.310, 2.345, 2.359,
    ]
    xs = [side_sign * ax for ax in (reversed(abs_xs) if side_sign < 0 else abs_xs)]
    rings = []
    for x in xs:
        ax = abs(x)
        y_aft = _monotone_interp(el_te, ax)
        chord = max(y_fwd - y_aft, 0.012)
        t_frac = min(ax / 2.25, 1.0)
        ht = 0.036 * (1.0 - t_frac) + 0.019 * t_frac
        if ax > 2.15:
            s = max(0.0, min(1.0, (2.360 - ax) / (2.360 - 2.15)))
            ht *= math.sqrt(max(s, 0.03))
        if ax < 0.16:
            s = max(0.0, min(1.0, (ax - 0.070) / (0.16 - 0.070)))
            ht *= 0.35 + 0.65 * math.sqrt(s)
        ht = min(ht, 0.24 * chord)
        rings.append(_airfoil_ring_xz(x, y_fwd, y_aft, z_mid, ht, n_side=12, blunt_te=0.07, d_nose=True))
    obj = _loft_closed_rings(name, rings, collection, mat, pivot=pivot, split_angle_deg=44.0)
    _set_part_tag(obj, 2)
    return obj


# ---------------------------------------------------------------------------
# Procedural Po-2 U-2VS details: 3-pane front windscreen & aft rear ShKAS mount
# ---------------------------------------------------------------------------


def build_front_windscreen(
    exterior: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> tuple[bpy.types.Object, list[bpy.types.Object]]:
    """Build authentic 3-panel U-2VS open-cockpit wrap windscreen (single-surface glass + thin steel frames).

    Returns (glass_obj, frame_objs) matching `build_po2_cockpit.py` coordinates to < 1 mm!
    """
    # 4 vertical posts (outer port, front port, front starboard, outer starboard)
    bl = (-WS_SIDE_HW_BOT, WS_SIDE_Y_BOT, WS_BOT_Z)
    fl = (-WS_CTR_HW_BOT, WS_CTR_Y_BOT, WS_BOT_Z)
    fr = (WS_CTR_HW_BOT, WS_CTR_Y_BOT, WS_BOT_Z)
    br = (WS_SIDE_HW_BOT, WS_SIDE_Y_BOT, WS_BOT_Z)

    tl = (-WS_SIDE_HW_TOP, WS_SIDE_Y_TOP, WS_TOP_Z)
    ufl = (-WS_CTR_HW_TOP, WS_CTR_Y_TOP, WS_TOP_Z)
    ufr = (WS_CTR_HW_TOP, WS_CTR_Y_TOP, WS_TOP_Z)
    tr = (WS_SIDE_HW_TOP, WS_SIDE_Y_TOP, WS_TOP_Z)

    # Single-surface outward-wound glazing panels (center pane + port/stbd wrap panes)
    # Outward normals point forward/outward (+Y / ±X / +Z)
    verts = [bl, fl, fr, br, tl, ufl, ufr, tr]
    faces = [
        (0, 1, 5, 4),  # Port side pane (outward -X/+Y)
        (1, 2, 6, 5),  # Center front pane (outward +Y/+Z)
        (2, 3, 7, 6),  # Starboard side pane (outward +X/+Y)
    ]
    glass = mesh_object("FrontWindscreenGlass", verts, faces, exterior, mats["glass"], smooth=False)
    bm = bmesh.new()
    bm.from_mesh(glass.data)
    for f in bm.faces:
        ctr = f.calc_center_median()
        out_hint = Vector((ctr.x, ctr.y - 0.10, ctr.z - 0.50))
        if f.normal.dot(out_hint) < 0.0:
            f.normal_flip()
    bm.to_mesh(glass.data)
    bm.free()

    # Thin dark-steel U-channel exterior windscreen framing (8 mm radius tubes along perimeter & 2 posts)
    r_f = 0.0075
    frames: list[bpy.types.Object] = [
        tube_from_points("ExtWsTopRail", [tl, ufl, ufr, tr], r_f, exterior, mats["dark"], resolution=2),
        tube_from_points("ExtWsBotRail", [bl, fl, fr, br], r_f * 1.15, exterior, mats["dark"], resolution=2),
        cylinder_between("ExtWsPostOL", bl, tl, r_f, exterior, mats["dark"], vertices=8),
        cylinder_between("ExtWsPostIL", fl, ufl, r_f * 0.90, exterior, mats["dark"], vertices=8),
        cylinder_between("ExtWsPostIR", fr, ufr, r_f * 0.90, exterior, mats["dark"], vertices=8),
        cylinder_between("ExtWsPostOR", br, tr, r_f, exterior, mats["dark"], vertices=8),
    ]
    return glass, frames


def build_exterior_rear_shkas_mount(
    exterior: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
    extra_cap_parts: list[bpy.types.Object] | None = None,
) -> None:
    """Build Spec 0095 exterior rear observer scarf ring + aft-facing 7.62 mm ShKAS mount.

    Nodes:
      - `ExteriorHideCap_rear`: circular Tur-8/scarf ring on rear cockpit coaming + 4 stanchions
        (plus rear cockpit rim/windscreen/tub so rear gunner view hides them cleanly)
      - `ExteriorTurretYaw_rear` -> `ExteriorTurretPitch_rear`: pintle yoke, 7.62 mm ShKAS
        receiver, ventilated cooling jacket, barrel, 500-rd ammo box, spade grips & ring sight.
    Automatically hidden in first-person Rear Gunner view by `AircraftVisual.CrewStations.cs`,
    and live-slewed when AI operates the rear gun!
    """
    # 1. Fixed scarf ring collar mounted on rear cockpit coaming rim (y = -0.82, z = +0.595)
    ring_pts = []
    n_seg = 24
    ring_cy = -0.82
    ring_z = 0.595
    rx, ry = 0.275, 0.305
    for i in range(n_seg + 1):
        a = math.tau * i / n_seg
        ring_pts.append((rx * math.cos(a), ring_cy + ry * math.sin(a), ring_z))
    cap_parts = [
        tube_from_points("RearScarfRing", ring_pts, 0.015, exterior, mats["dark"], resolution=2),
    ]
    for ang_d in (-135, -45, 45, 135):
        a = math.radians(ang_d)
        px = rx * math.cos(a)
        py = ring_cy + ry * math.sin(a)
        cap_parts.append(
            cylinder_between(f"RearRingPost_{ang_d}", (px, py, ring_z - 0.08), (px, py, ring_z), 0.011, exterior, mats["dark"], vertices=8)
        )
    if extra_cap_parts:
        cap_parts.extend(extra_cap_parts)
    join_meshes("ExteriorHideCap_rear", cap_parts, exterior)

    # 2. Slewing yaw & pitch hierarchy at REAR_GUN_PIVOT_BL = (0.0, -1.060, +0.720)
    yaw_empty = empty("ExteriorTurretYaw_rear", REAR_GUN_PIVOT_BL, exterior)
    # Neutral rest pose: pointing aft (-Y) elevated +22 deg clear of the vertical fin!
    pitch_empty = empty("ExteriorTurretPitch_rear", REAR_GUN_PIVOT_BL, exterior)
    parent_keep(pitch_empty, yaw_empty)

    # Pintle column & U-yoke under ExteriorTurretYaw_rear (local origin at (0, 0, 0) -> world REAR_GUN_PIVOT_BL)
    yaw_parts = [
        cylinder_between("ExtShkasPost", (0.0, 0.0, -0.125), (0.0, 0.0, -0.020), 0.016, exterior, mats["gun_metal"], vertices=10),
        cylinder_between("ExtShkasYokeL", (0.0, 0.0, -0.025), (-0.042, 0.0, 0.006), 0.010, exterior, mats["gun_metal"], vertices=8),
        cylinder_between("ExtShkasYokeR", (0.0, 0.0, -0.025), (0.042, 0.0, 0.006), 0.010, exterior, mats["gun_metal"], vertices=8),
    ]
    yaw_mesh = join_meshes("ExteriorShkasYoke", yaw_parts, exterior)
    bpy.context.view_layer.update()
    yaw_mesh.data.transform(yaw_mesh.matrix_world)
    yaw_mesh.matrix_world = Matrix.Identity(4)
    yaw_mesh.parent = yaw_empty

    # 7.62 mm ShKAS gun assembly built directly in local pitch frame around (0, 0, 0),
    # pointing AFT (-Y) elevated +22 deg clear of the vertical fin!
    el = math.radians(REAR_GUN_START_EL_DEG)
    ce, se = math.cos(el), math.sin(el)

    def gun_pt(lx: float, ly_aft: float, lz_up: float) -> tuple[float, float, float]:
        # ly_aft > 0 extends AFT (-Y) along bore; lz_up > 0 is local up perpendicular to bore
        by = -ly_aft * ce - lz_up * se
        bz = ly_aft * se + lz_up * ce
        return (lx, by, bz)

    gun_parts = [
        # Receiver body
        cylinder_between("ExtShkasRecv", gun_pt(0.0, -0.14, 0.0), gun_pt(0.0, 0.16, 0.0), 0.028, exterior, mats["gun_metal"], vertices=10),
        # Perforated barrel cooling jacket & muzzle
        cylinder_between("ExtShkasJacket", gun_pt(0.0, 0.16, 0.0), gun_pt(0.0, 0.56, 0.0), 0.019, exterior, mats["gun_metal"], vertices=10),
        cylinder_between("ExtShkasBarrel", gun_pt(0.0, 0.56, 0.0), gun_pt(0.0, 0.66, 0.0), 0.011, exterior, mats["dark"], vertices=10),
        cylinder_between("ExtShkasFlash", gun_pt(0.0, 0.65, 0.0), gun_pt(0.0, 0.70, 0.0), 0.015, exterior, mats["exhaust_bore"], vertices=10),
        # Port side 500-round ShKAS sheet-metal ammo box
        cylinder_between("ExtShkasAmmoBox", gun_pt(-0.085, -0.05, -0.045), gun_pt(-0.085, 0.09, -0.045), 0.058, exterior, mats["dark"], vertices=8),
        # Twin rear spade grips & backplate
        cylinder_between("ExtShkasGripL", gun_pt(-0.055, -0.20, -0.04), gun_pt(-0.055, -0.20, 0.04), 0.010, exterior, mats["leather"], vertices=8),
        cylinder_between("ExtShkasGripR", gun_pt(0.055, -0.20, -0.04), gun_pt(0.055, -0.20, 0.04), 0.010, exterior, mats["leather"], vertices=8),
        cylinder_between("ExtShkasGripBar", gun_pt(-0.055, -0.20, 0.0), gun_pt(0.055, -0.20, 0.0), 0.008, exterior, mats["gun_metal"], vertices=8),
        # AA ring sight post + circular ring
        cylinder_between("ExtShkasSightPost", gun_pt(0.0, 0.18, 0.025), gun_pt(0.0, 0.18, 0.085), 0.005, exterior, mats["gun_metal"], vertices=6),
    ]
    sight_ring_pts = [
        gun_pt(0.040 * math.cos(math.tau * k / 16), 0.18, 0.115 + 0.040 * math.sin(math.tau * k / 16))
        for k in range(17)
    ]
    gun_parts.append(tube_from_points("ExtShkasRingSight", sight_ring_pts, 0.004, exterior, mats["gun_metal"], resolution=2))

    gun_mesh = join_meshes("ExteriorShkasGun", gun_parts, exterior)
    bpy.context.view_layer.update()
    gun_mesh.data.transform(gun_mesh.matrix_world)
    gun_mesh.matrix_world = Matrix.Identity(4)
    gun_mesh.parent = pitch_empty


def build_legacy_cockpit_fallback(
    cockpit_col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> bpy.types.Object:
    """Minimal CockpitInterior fallback node (hidden whenever hero cockpit is active)."""
    root = empty("CockpitInterior", (0.0, 0.0, 0.0), cockpit_col)
    parts = [
        box("FallbackFloor", (0.0, -0.05, -0.40), (0.56, 0.68, 0.03), cockpit_col, mats["cockpit_dark"]),
        box("FallbackPanel", (0.0, 0.30, 0.30), (0.50, 0.03, 0.28), cockpit_col, mats["cockpit_dark"]),
        box("FallbackSeat", (0.0, -0.26, 0.08), (0.40, 0.05, 0.44), cockpit_col, mats["leather"]),
    ]
    joined = join_meshes("CockpitFallbackMesh", parts, cockpit_col)
    parent_keep(joined, root)
    return root


# ---------------------------------------------------------------------------
# 4K Geometry Buffer Baker for build_po2_skin.py
# ---------------------------------------------------------------------------


def bake_geometry_buffers(objects: list[bpy.types.Object], out_dir: str, size: int = 4096) -> None:
    """Bake 4K UV-space world Position, Normal, and PartTag buffers via Cycles EMIT."""
    import numpy as np

    collection = objects[0].users_collection[0]
    copies: list[bpy.types.Object] = []
    for obj in objects:
        airframe_slots = {
            i for i, m in enumerate(obj.data.materials) if m and m.name == "airframe"
        }
        if not airframe_slots:
            continue
        copy = obj.copy()
        copy.data = obj.data.copy()
        copy.parent = None
        copy.matrix_world = obj.matrix_world.copy()
        copy.hide_render = False
        collection.objects.link(copy)

        bm = bmesh.new()
        bm.from_mesh(copy.data)
        drop = [f for f in bm.faces if f.material_index not in airframe_slots]
        if drop:
            bmesh.ops.delete(bm, geom=drop, context="FACES")
        bm.to_mesh(copy.data)
        bm.free()
        if len(copy.data.polygons) == 0:
            bpy.data.objects.remove(copy, do_unlink=True)
            continue

        # Part tags (encoded as tag/10.0 in R):
        # 0 = fuselage, 1 = wings, 2 = htail/elevators, 3 = vtail/rudder, 4 = ailerons, 5 = struts
        name = obj.name
        if name.startswith("Fuselage"):
            base_tag = 0
        elif name in ("ElevatorL", "ElevatorR"):
            base_tag = 2
        elif name == "Rudder":
            base_tag = 3
        elif name.startswith("Aileron"):
            base_tag = 4
        elif name.startswith("Gear"):
            base_tag = 5
        else:
            base_tag = 1

        col_attr = copy.data.color_attributes.get("part_tag")
        if col_attr is None:
            col_attr = copy.data.color_attributes.new(name="part_tag", type="FLOAT_COLOR", domain="CORNER")
            mw = copy.matrix_world
            for poly in copy.data.polygons:
                ctr = mw @ poly.center
                t = base_tag
                if base_tag == 1:
                    if ctr.y < -3.50:
                        if abs(ctr.x) < 0.14 and ctr.z > 0.20:
                            t = 3  # vertical fin
                        else:
                            t = 2  # horizontal tailplane
                    elif 0.30 < ctr.z < 1.18 and (abs(ctr.x) < 0.90 or (3.90 < abs(ctr.x) < 4.55)):
                        t = 5  # cabane & interplane struts
                val = (t / 10.0, 1.0, 0.0, 1.0)
                for li in poly.loop_indices:
                    col_attr.data[li].color = val
        copies.append(copy)

    bpy.ops.object.select_all(action="DESELECT")
    for c in copies:
        c.select_set(True)
    bpy.context.view_layer.objects.active = copies[0]
    bpy.ops.object.join()
    proxy = bpy.context.view_layer.objects.active
    proxy.name = "SkinBakeProxy"
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    scene = bpy.context.scene
    prev_engine = scene.render.engine
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    scene.render.bake.margin = 16
    scene.render.bake.margin_type = "EXTEND"
    scene.render.bake.use_clear = True

    hidden_state = [(o, o.hide_render) for o in bpy.data.objects if o is not proxy]
    for o, _ in hidden_state:
        o.hide_render = True
    proxy.hide_render = False

    def run_emit_bake(mat_name: str, setup_fn, out_npy: str, channels: int = 3) -> None:
        mat = bpy.data.materials.new(mat_name)
        mat.use_nodes = True
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        nodes.clear()
        out_node = nodes.new("ShaderNodeOutputMaterial")
        emit = nodes.new("ShaderNodeEmission")
        links.new(emit.outputs["Emission"], out_node.inputs["Surface"])
        setup_fn(nodes, links, emit)

        img = bpy.data.images.new(f"Bake_{mat_name}", width=size, height=size, alpha=False, float_buffer=True)
        img.colorspace_settings.name = "Non-Color"
        tex_node = nodes.new("ShaderNodeTexImage")
        tex_node.image = img
        nodes.active = tex_node

        proxy.data.materials.clear()
        proxy.data.materials.append(mat)
        bpy.ops.object.select_all(action="DESELECT")
        proxy.select_set(True)
        bpy.context.view_layer.objects.active = proxy
        bpy.ops.object.bake(type="EMIT")

        buf = np.empty(size * size * 4, dtype=np.float32)
        img.pixels.foreach_get(buf)
        arr = buf.reshape((size, size, 4))[::-1, :, :channels].copy()
        np.save(out_npy, arr)
        bpy.data.images.remove(img)
        bpy.data.materials.remove(mat)
        print(f"[po2] baked {out_npy} ({arr.shape})")

    def setup_pos(nodes, links, emit):
        geom = nodes.new("ShaderNodeNewGeometry")
        add = nodes.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        add.inputs[1].default_value = (10.0, 10.0, 10.0)
        links.new(geom.outputs["Position"], add.inputs[0])
        links.new(add.outputs["Vector"], emit.inputs["Color"])

    def setup_nrm(nodes, links, emit):
        geom = nodes.new("ShaderNodeNewGeometry")
        scale = nodes.new("ShaderNodeVectorMath")
        scale.operation = "SCALE"
        scale.inputs["Scale"].default_value = 0.5
        add = nodes.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        add.inputs[1].default_value = (0.5, 0.5, 0.5)
        links.new(geom.outputs["Normal"], scale.inputs[0])
        links.new(scale.outputs["Vector"], add.inputs[0])
        links.new(add.outputs["Vector"], emit.inputs["Color"])

    def setup_tag(nodes, links, emit):
        attr = nodes.new("ShaderNodeAttribute")
        attr.attribute_name = "part_tag"
        links.new(attr.outputs["Color"], emit.inputs["Color"])

    run_emit_bake("BakePos", setup_pos, os.path.join(out_dir, "pos.npy"), channels=3)
    run_emit_bake("BakeNrm", setup_nrm, os.path.join(out_dir, "nrm.npy"), channels=3)
    run_emit_bake("BakeTag", setup_tag, os.path.join(out_dir, "tag.npy"), channels=2)

    for o, st in hidden_state:
        o.hide_render = st
    bpy.data.objects.remove(proxy, do_unlink=True)
    scene.render.engine = prev_engine


# ---------------------------------------------------------------------------
# Main build pipeline
# ---------------------------------------------------------------------------


def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default=DEFAULT_SOURCE_GLB)
    return parser.parse_args(argv)


def main() -> None:
    args = parse_args()
    fast = os.environ.get("AIRCRAFT_FAST", "0") == "1"

    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    model_dir = os.path.join(root, "game", "assets", "aircraft", AIRCRAFT_ID, "model")
    texture_dir = os.path.join(model_dir, "textures")
    source_dir = os.path.join(root, "art", "aircraft", AIRCRAFT_ID)
    os.makedirs(texture_dir, exist_ok=True)
    os.makedirs(source_dir, exist_ok=True)

    if not os.path.isfile(args.source):
        raise FileNotFoundError(f"Source CC0 GLB not found: {args.source}")

    # 1. Import source GLB, align to Iron Skies Blender datum, strip ALL source materials/UVs
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=args.source)

    m_align = (
        Matrix.Translation(SHIFT)
        @ Matrix.Rotation(math.radians(-MGG8_PITCH_DEG), 4, "X")
        @ Matrix.Rotation(math.pi, 4, "Z")
    )

    raw_objs: dict[str, bpy.types.Object] = {}
    for obj in list(bpy.data.objects):
        if obj.type != "MESH":
            continue
        obj.data.transform(m_align @ obj.matrix_world)
        obj.matrix_world = Matrix.Identity(4)
        obj.data.materials.clear()
        while obj.data.uv_layers:
            obj.data.uv_layers.remove(obj.data.uv_layers[0])
        obj.data.update()
        raw_objs[obj.name] = obj

    # Extract connected islands BEFORE completely purging the imported scene
    wing_top_isls = extract_islands(raw_objs["Object_4"], weld_dist=0.0005)
    wing_bot_isls = extract_islands(raw_objs["Object_5"], weld_dist=0.0005)
    detail_isls = extract_islands(raw_objs["Object_7"], weld_dist=0.0005)
    fuse_p_side_isls = extract_islands(raw_objs["Object_9"], weld_dist=0.0005)
    fuse_parts_isls = (
        extract_islands(raw_objs["Object_11"], weld_dist=0.0005)
        + extract_islands(raw_objs["Object_12"], weld_dist=0.0005)
        + extract_islands(raw_objs["Object_14"], weld_dist=0.0005)
        + extract_islands(raw_objs["Object_15"], weld_dist=0.0005)
        + extract_islands(raw_objs["Object_16"], weld_dist=0.0005)
    )
    prop_isls = extract_islands(raw_objs["Object_18"], weld_dist=0.0005)
    raw_ws_isls = extract_islands(raw_objs["Object_20"], weld_dist=0.0005)

    # Completely reset scene so ZERO bundled textures/materials/images from source GLB survive
    reset_scene()

    # 2. Classify fuselage & vertical tail islands from Object_9 + Object_11/12/14/15/16
    rudder_isls: list[dict] = []
    fin_isls: list[dict] = []
    fuse_isls: list[dict] = list(fuse_parts_isls)
    for isl in fuse_p_side_isls:
        if isl["n_faces"] > 20000:
            rudder_isls.append(isl)
        elif isl["max"].y < -3.0:
            fin_isls.append(isl)
        else:
            fuse_isls.append(isl)
    assert len(rudder_isls) == 1 and len(fin_isls) == 1, f"Unexpected vtail split: {len(rudder_isls)}/{len(fin_isls)}"

    # 3. Classify wings, tailplane, elevators, upper/lower ailerons from Object_4 + Object_5
    w_grp: dict[str, list[dict]] = {
        "upper_wing": [], "lower_wing": [], "tailplane": [],
        "elevator_l": [], "elevator_r": [],
        "aileron_up_l": [], "aileron_up_r": [],
        "aileron_lo_l": [], "aileron_lo_r": [],
    }
    for isl in wing_top_isls + wing_bot_isls:
        mn, mx, ctr, nf = isl["min"], isl["max"], isl["ctr"], isl["n_faces"]
        if mx.y < -4.0:
            if mn.y < -5.0:
                w_grp["elevator_l" if ctr.x < 0 else "elevator_r"].append(isl)
            else:
                w_grp["tailplane"].append(isl)
        elif mn.z > 0.8:
            if (mx.x - mn.x) > 8.0:
                w_grp["upper_wing"].append(isl)
            else:
                w_grp["aileron_up_l" if ctr.x < 0 else "aileron_up_r"].append(isl)
        else:
            if (mx.x - mn.x) > 3.5:
                w_grp["lower_wing"].append(isl)
            else:
                w_grp["aileron_lo_l" if ctr.x < 0 else "aileron_lo_r"].append(isl)

    for k in ("upper_wing", "tailplane", "elevator_l", "elevator_r", "aileron_up_l", "aileron_up_r", "aileron_lo_l", "aileron_lo_r"):
        assert len(w_grp[k]) == 2, f"Expected 2 top/bot islands in {k}, got {len(w_grp[k])}"
    assert len(w_grp["lower_wing"]) == 4, f"Expected 4 lower wing islands, got {len(w_grp['lower_wing'])}"

    # 4. Classify ALL 219 detail islands from Object_7 with MANDATORY decal stripping
    stripped = {"fin_star": 0, "fuse_star": 0, "wing_star": 0, "fin_num": 0, "prop_logo": 0, "raw_rear_mg": 0}
    d_grp: dict[str, list[dict]] = {
        "prop_hub": [],
        "engine_cyls": [], "engine_metal": [], "exhaust": [],
        "tyre_l": [], "tyre_r": [], "hub_l": [], "hub_r": [],
        "gear_strut_l": [], "gear_strut_r": [], "gear_axle": [],
        "tail_skid": [],
        "interplane_struts": [], "cabane_struts": [], "strut_fittings": [],
        "rigging_wires": [], "tail_struts": [], "tail_wires": [],
        "wingtip_skids": [], "pitot": [], "footstep": [],
        "cockpit_coaming": [], "cockpit_tub": [], "cockpit_interior": [],
        "rear_ws_rim": [],
    }
    for isl in detail_isls:
        mn, mx, ctr, nf = isl["min"], isl["max"], isl["ctr"], isl["n_faces"]
        ax = abs(ctr.x)
        sz = mx - mn

        # --- MANDATORY STRIP 1: 3D Red Stars (fin, fuselage flanks, lower wings) ---
        if nf == 550 and mx.y < -4.5 and mn.z > 0.8:
            stripped["fin_star"] += 1
            continue
        if nf == 550 and -2.6 < ctr.y < -1.5 and 0.25 < ax < 0.45:
            stripped["fuse_star"] += 1
            continue
        if nf == 550 and 2.5 < ax < 4.1 and mx.z < -0.45:
            stripped["wing_star"] += 1
            continue
        # --- MANDATORY STRIP 2: 3D fin/rudder tactical numbers ---
        if nf in (398, 208) and mx.y < -4.9 and 0.65 < mn.z and mx.z < 1.05 and ax < 0.06:
            stripped["fin_num"] += 1
            continue
        # --- MANDATORY STRIP 3: 3D propeller blade logo discs ---
        if nf in (246, 238, 234) and mn.y > 2.30 and 0.25 < ax < 0.45:
            stripped["prop_logo"] += 1
            continue
        # --- MANDATORY STRIP 4: Raw forward-stowed rear MG (replaced with proper aft Spec 0095 ShKAS) ---
        if mn.x > -0.05 and mx.x < 0.25 and -1.30 < mn.y < -0.35 and mn.z > 0.50:
            stripped["raw_rear_mg"] += 1
            continue

        # --- Propeller hub & 6 hub bolts ---
        if mn.y > 2.20 and ax < 0.15:
            d_grp["prop_hub"].append(isl)
            continue

        # --- 5-cylinder Shvetsov M-11D exposed radial engine ---
        if mn.y > 1.70:
            if nf >= 1900 or (nf == 216) or (nf == 24):
                d_grp["engine_cyls"].append(isl)
            else:
                d_grp["engine_metal"].append(isl)
            continue

        # --- Main fixed landing gear wheels & hubs ---
        if 0.70 < ax < 0.96 and mx.z < -0.90:
            side = "l" if ctr.x < 0.0 else "r"
            if nf > 1000:
                d_grp[f"tyre_{side}"].append(isl)
            else:
                d_grp[f"hub_{side}"].append(isl)
            continue

        # --- Main landing gear V-struts, cross-bracing & spreader axle ---
        if mx.z < -0.40 and ax < 0.80 and mn.y > 0.20:
            if sz.x > 0.90:
                d_grp["gear_axle"].append(isl)
            else:
                d_grp["gear_strut_l" if ctr.x < 0.0 else "gear_strut_r"].append(isl)
            continue

        # --- Tail skid ---
        if mx.y < -4.0 and mx.z < -0.20:
            d_grp["tail_skid"].append(isl)
            continue

        # --- Open cockpits (coaming rings, tubs, seats, sticks, rear windscreen rim) ---
        if -1.20 < mn.y and mx.y < 0.45 and ax < 0.40 and mn.z > -0.60 and mx.z < 0.80:
            if nf > 2000:
                d_grp["cockpit_coaming"].append(isl)
            elif nf == 204 and mn.z > 0.70:
                if ctr.y < 0.0:
                    d_grp["rear_ws_rim"].append(isl)
                # Strip raw front windscreen rim (replaced by our crisp 3-panel U-2VS windscreen)
            elif nf == 1180:
                d_grp["cockpit_tub"].append(isl)
            else:
                d_grp["cockpit_interior"].append(isl)
            continue

        # --- Wingtip skids & pitot/venturi ---
        if ax > 4.55 and mx.z < -0.35:
            d_grp["wingtip_skids"].append(isl)
            continue
        if ax > 4.10 and 0.45 < mn.z < 0.65:
            d_grp["pitot"].append(isl)
            continue

        # --- Interplane struts, cabane struts & strut fittings ---
        if 3.9 < ax < 4.5 and (mx.z - mn.z) > 1.4:
            d_grp["interplane_struts"].append(isl)
            continue
        if 3.9 < ax < 4.5 and (mx.z - mn.z) < 0.05:
            d_grp["strut_fittings"].append(isl)
            continue
        if 0.30 < ax < 0.90 and mn.z > 0.30 and mx.z > 1.0:
            d_grp["cabane_struts"].append(isl)
            continue

        # --- Interplane & cabane cross-bracing rigging wires ---
        if sz.x > 1.0 and sz.z > 0.7:
            d_grp["rigging_wires"].append(isl)
            continue

        # --- Tailplane bracing struts, tail wires, rudder sternpost & control horns ---
        if mx.y < -3.5 and mn.z > -0.30:
            if nf == 40 and sz.x > 0.8:
                d_grp["tail_struts"].append(isl)
            else:
                d_grp["tail_wires"].append(isl)
            continue

        # --- M-11D port exhaust pipe ---
        if mn.y > 0.40 and mx.z < -0.20 and ax < 0.55:
            d_grp["exhaust"].append(isl)
            continue

        # --- Port pilot footstep stirrup ---
        d_grp["footstep"].append(isl)

    print(f"[po2] Stripped source decals/raw MG: {stripped}")
    assert stripped["fin_star"] == 6, stripped
    assert stripped["fuse_star"] == 6, stripped
    assert stripped["wing_star"] == 4, stripped
    assert stripped["fin_num"] == 4, stripped
    assert stripped["prop_logo"] == 4, stripped
    assert stripped["raw_rear_mg"] == 7, stripped

    # Rear curved windscreen glass from raw_ws_isls (strip front raw windscreen, build 3-pane U-2VS instead)
    rear_ws_glass_isls = [isl for isl in raw_ws_isls if isl["ctr"].y < 0.0]
    assert len(rear_ws_glass_isls) == 1

    # 5. Create collections and clean PBR materials
    exterior = new_collection("Exterior")
    cockpit = new_collection("Cockpit")

    albedo_path = os.path.join(texture_dir, "po2_paint_albedo.png")
    normal_path = os.path.join(texture_dir, "po2_camo_normal.png")
    orm_path = os.path.join(texture_dir, "po2_camo_orm.png")
    ao_path = os.path.join(texture_dir, "po2_camo_ao.png")

    def _ensure_placeholder_png(path: str, rgba: tuple[float, float, float, float]) -> None:
        if os.path.isfile(path):
            return
        img = bpy.data.images.new("_ph", width=16, height=16, alpha=False)
        img.pixels = list(rgba) * (16 * 16)
        img.filepath_raw = path
        img.file_format = "PNG"
        img.save()
        bpy.data.images.remove(img)

    _ensure_placeholder_png(albedo_path, (0.24, 0.32, 0.19, 1.0))
    _ensure_placeholder_png(normal_path, (0.5, 0.5, 1.0, 1.0))
    _ensure_placeholder_png(orm_path, (1.0, 0.80, 0.02, 1.0))

    mats = {
        "airframe": image_material(
            "airframe",
            albedo_path,
            roughness=0.80,
            metallic=0.02,
            normal_path=normal_path,
            orm_path=orm_path,
        ),
        "dark": material("dark_metal", (0.08, 0.085, 0.085), roughness=0.52, metallic=0.68),
        "gun_metal": material("gun_metal", (0.11, 0.12, 0.13), roughness=0.42, metallic=0.84),
        "cyl_iron": material("cyl_iron", (0.14, 0.145, 0.15), roughness=0.56, metallic=0.78),
        "crankcase": material("crankcase", (0.36, 0.38, 0.38), roughness=0.44, metallic=0.74),
        "hot_steel": material("hot_steel", (0.20, 0.13, 0.095), roughness=0.68, metallic=0.70),
        "exhaust_bore": material("exhaust_bore", (0.025, 0.025, 0.025), roughness=0.92, metallic=0.05),
        "prop_wood": material("prop_wood", (0.15, 0.078, 0.036), roughness=0.32, metallic=0.04),
        "tyre": material("tyre", (0.048, 0.048, 0.046), roughness=0.88, metallic=0.02),
        "metal_hub": material("metal_hub", (0.22, 0.25, 0.20), roughness=0.48, metallic=0.62),
        "wire": material("rigging_wire", (0.16, 0.17, 0.18), roughness=0.38, metallic=0.85),
        "wood_skid": material("wood_skid", (0.26, 0.17, 0.09), roughness=0.72, metallic=0.04),
        "glass": material("glass", (0.76, 0.86, 0.89), roughness=0.06, metallic=0.0, alpha=0.22),
        "cockpit_dark": material("cockpit_dark", (0.11, 0.115, 0.105), roughness=0.76, metallic=0.08),
        "leather": material("leather", (0.18, 0.095, 0.050), roughness=0.72, metallic=0.02),
    }

    # 6. Spec 0140 fuselage outline corrections matching 1946 manual Rys. 18a/b/c
    #    (forward M-11D upper cowl, lower belly depth, rear spine/belly sweep & rear taper;
    #    leaves cockpit opening/coaming, wings, main wheels, and rear ShKAS 100% intact).
    def _ss(t: float) -> float:
        t = min(max(t, 0.0), 1.0)
        return t * t * (3.0 - 2.0 * t)

    def _bump(val: float, v0: float, vc: float, v1: float) -> float:
        if val <= v0 or val >= v1:
            return 0.0
        return _ss((val - v0) / (vc - v0) if val < vc else (v1 - val) / (v1 - vc))

    for isl in fuse_isls:
        new_coords = []
        for p in isl["coords"]:
            x, y, z = p.x, p.y, p.z
            # 1. Forward plywood nose cowling top ahead of firewall (y > 1.32, z > 0.05)
            if y > 1.32 and z > 0.05:
                z += 0.118 * _ss((y - 1.32) / 0.44) * _ss((z - 0.05) / 0.24)
            # 2. Forward & mid lower belly depth (y in [-1.45, +1.85], z < -0.18)
            if -1.45 < y < 1.85 and z < -0.18:
                w_z = _ss((-0.18 - z) / 0.34)
                w_aft = _ss((y + 1.45) / 0.85)
                amp = 0.058 * _ss((y + 0.20) / 1.20) + 0.042 * (1.0 - _ss((y + 0.20) / 1.20))
                z -= amp * w_aft * w_z
            # 3. Rear fuselage dorsal turtledeck & upper flank lift (y < -1.28, z > -0.02)
            if y < -1.28 and z > -0.02:
                z += 0.050 * _ss((-1.28 - y) / 0.52) * _ss((z + 0.02) / 0.30)
            # 4. Rear fuselage lower belly upward sweep (y < -3.00, z < 0.02)
            if y < -3.00 and z < 0.02:
                z += 0.062 * _ss((-3.00 - y) / 1.80) * _ss((0.02 - z) / 0.18)
            # 5. Rear fuselage plan taper around y = -2.50 (0.351 m -> 0.320 m per Rys. 18b)
            if -3.55 < y < -1.28:
                x *= 1.0 - 0.092 * _bump(y, -3.55, -2.50, -1.28)
            new_coords.append(Vector((x, y, z)))
        isl["coords"] = new_coords

    # Keep tail skid top seated cleanly inside the raised rear belly while keeping bottom contact unchanged
    for isl in d_grp["tail_skid"]:
        isl["coords"] = [
            Vector((p.x, p.y, p.z + 0.042 * _ss((p.z + 0.36) / 0.11)))
            for p in isl["coords"]
        ]
    # Keep tailplane bracing struts & tail wires aligned with z_mid = 0.355 (+11 mm)
    for grp_key in ("tail_struts", "tail_wires"):
        for isl in d_grp[grp_key]:
            isl["coords"] = [
                Vector((p.x, p.y, p.z + 0.011 * _ss((p.z + 0.10) / 0.35)))
                for p in isl["coords"]
            ]

    # Fuselage intact reference -> bisect into FuselageFront / FuselageCenter / FuselageRear
    fuse_intact = make_mesh_from_islands(
        "FuselageIntactRef",
        fuse_isls,
        exterior,
        mats["airframe"],
        decimate_ratio=0.48,
        split_angle_deg=180.0,
        weld_dist=0.0015,
    )
    bisect_y_segment(fuse_intact, fuse_intact, "FuselageFront", FUSELAGE_CUT_FRONT_Y, None, exterior, mats["airframe"])
    bisect_y_segment(fuse_intact, fuse_intact, "FuselageCenter", FUSELAGE_CUT_REAR_Y, FUSELAGE_CUT_FRONT_Y, exterior, mats["airframe"])
    bisect_y_segment(fuse_intact, fuse_intact, "FuselageRear", None, FUSELAGE_CUT_REAR_Y, exterior, mats["airframe"])
    bpy.data.objects.remove(fuse_intact, do_unlink=True)

    # 7. Hinged control surfaces with exact leading-edge pivots (Pivot = Vec3F.Zero in C#!)
    kinematics_report: dict[str, dict] = {}

    def build_hinged(name: str, isls: list[dict], decimate: float) -> bpy.types.Object:
        piv, axis = fit_control_surface_hinge(isls)
        godot_axis = (round(axis.x, 4), round(axis.z, 4), round(-axis.y, 4))
        kinematics_report[name] = {
            "pivot_blender": [round(piv.x, 4), round(piv.y, 4), round(piv.z, 4)],
            "axis_godot": list(godot_axis),
        }
        return make_mesh_from_islands(
            name, isls, exterior, mats["airframe"],
            pivot=piv, decimate_ratio=decimate, split_angle_deg=35.0, weld_dist=0.0015,
        )

    # Upper biplane ailerons (primary AileronL/R contract nodes)
    build_hinged("AileronL", w_grp["aileron_up_l"], 0.36)
    build_hinged("AileronR", w_grp["aileron_up_r"], 0.36)
    # Lower biplane ailerons (linked in unison via AircraftVisual.ControlRigs.cs!)
    build_hinged("AileronLowerL", w_grp["aileron_lo_l"], 0.36)
    build_hinged("AileronLowerR", w_grp["aileron_lo_r"], 0.36)
    # Clean procedural split elevators on exact ProfilePo2 runtime hinge (fixes decimated saw-tooth LE & inverted faces)
    for el_name, sgn in (("ElevatorL", -1.0), ("ElevatorR", 1.0)):
        el_piv = Vector((sgn * 1.1965, -4.8232, 0.3550))
        kinematics_report[el_name] = {
            "pivot_blender": [round(el_piv.x, 4), round(el_piv.y, 4), round(el_piv.z, 4)],
            "axis_godot": [1.0, 0.0, 0.0],
        }
        build_po2_elevator(el_name, sgn, exterior, mats["airframe"], pivot=el_piv)
    # Clean procedural horn-balanced rudder pivoting on exact vertical sternpost (y = -4.925)
    rudder_piv = Vector((0.0, -4.925, 0.450))
    kinematics_report["Rudder"] = {
        "pivot_blender": [0.0, -4.925, 0.450],
        "axis_godot": [0.0, 1.0, 0.0],
    }
    build_po2_rudder(exterior, mats["airframe"], pivot=rudder_piv)
    # Minimal zero-deflection FlapL/FlapR contract empties (Polikarpov Po-2 had no wing flaps)
    empty("FlapL", (-1.80, -1.00, -0.42), exterior)
    empty("FlapR", (1.80, -1.00, -0.42), exterior)

    print("[po2] Measured control-surface hinges (Pivot = Vec3F.Zero in FleetExteriorKinematicsModel):")
    for k, v in kinematics_report.items():
        print(f"  {k:14s}: pivot_bl={v['pivot_blender']} axis_godot={v['axis_godot']}")

    # 8. Static painted biplane airframe (ExteriorStatic) — stamp exact part_tag BEFORE joining!
    uw_obj = make_mesh_from_islands("UpperWing", w_grp["upper_wing"], exterior, mats["airframe"], decimate_ratio=0.45, split_angle_deg=44.0, weld_dist=0.0015)
    _set_part_tag(uw_obj, 1)
    lw_obj = make_mesh_from_islands("LowerWing", w_grp["lower_wing"], exterior, mats["airframe"], decimate_ratio=0.45, split_angle_deg=44.0, weld_dist=0.0015)
    _set_part_tag(lw_obj, 1)
    tp_obj = build_po2_tailplane(exterior, mats["airframe"])
    fin_obj = build_po2_fin(exterior, mats["airframe"])
    is_obj = make_mesh_from_islands("InterplaneStruts", d_grp["interplane_struts"], exterior, mats["airframe"], split_angle_deg=42.0)
    _set_part_tag(is_obj, 5)
    cs_obj = make_mesh_from_islands("CabaneStruts", d_grp["cabane_struts"], exterior, mats["airframe"], split_angle_deg=42.0)
    _set_part_tag(cs_obj, 5)
    ts_obj = make_mesh_from_islands("TailBracingStruts", d_grp["tail_struts"], exterior, mats["airframe"], split_angle_deg=42.0)
    _set_part_tag(ts_obj, 5)
    static_painted = [uw_obj, lw_obj, tp_obj, fin_obj, is_obj, cs_obj, ts_obj]
    join_meshes("ExteriorStatic", static_painted, exterior)

    # 9. Static unpainted exterior hardware (ExteriorHardware: M-11D radial, exhaust, rigging wires, skids)
    hw_parts: list[bpy.types.Object] = [
        make_mesh_from_islands("M11D_Cylinders", d_grp["engine_cyls"], exterior, mats["cyl_iron"], decimate_ratio=0.42, split_angle_deg=45.0),
        make_mesh_from_islands("M11D_Crankcase", d_grp["engine_metal"], exterior, mats["crankcase"], decimate_ratio=0.55, split_angle_deg=45.0),
        make_mesh_from_islands("M11D_Exhaust", d_grp["exhaust"], exterior, mats["hot_steel"], split_angle_deg=45.0),
        make_mesh_from_islands("RiggingWires", d_grp["rigging_wires"], exterior, mats["wire"], split_angle_deg=60.0),
        make_mesh_from_islands("TailWiresHorns", d_grp["tail_wires"], exterior, mats["wire"], split_angle_deg=60.0),
        make_mesh_from_islands("StrutFittings", d_grp["strut_fittings"], exterior, mats["dark"], split_angle_deg=45.0),
        make_mesh_from_islands("WingtipSkids", d_grp["wingtip_skids"], exterior, mats["wood_skid"], split_angle_deg=45.0),
        make_mesh_from_islands("PitotVenturi", d_grp["pitot"], exterior, mats["crankcase"], split_angle_deg=45.0),
    ]
    if d_grp["footstep"]:
        hw_parts.append(make_mesh_from_islands("PilotFootStep", d_grp["footstep"], exterior, mats["dark"], split_angle_deg=45.0))
    join_meshes("ExteriorHardware", hw_parts, exterior)

    # 10. Propeller (EMPTY at M-11D thrust axis; 2 laminated wooden blades + hub plate)
    prop_blade_isls = [isl for isl in prop_isls if isl["n_faces"] > 500]
    prop_center_isls = [isl for isl in prop_isls if isl["n_faces"] <= 500] + d_grp["prop_hub"]
    blade_pts = [p for isl in prop_blade_isls for p in isl["coords"]]
    prop_y = sum(p.y for p in blade_pts) / len(blade_pts)
    prop_pivot = Vector((0.0, prop_y, THRUST_Z))
    prop_empty = empty("Propeller", prop_pivot, exterior)
    blades_obj = make_mesh_from_islands(
        "PropBlades", prop_blade_isls, exterior, mats["prop_wood"],
        pivot=prop_pivot, decimate_ratio=0.38, split_angle_deg=40.0,
    )
    parent_keep(blades_obj, prop_empty)
    hub_obj = make_mesh_from_islands(
        "PropHub", prop_center_isls, exterior, mats["metal_hub"],
        pivot=prop_pivot, decimate_ratio=0.55, split_angle_deg=42.0,
    )
    parent_keep(hub_obj, prop_empty)

    # 11. Front open-cockpit 3-panel windscreen (`Canopy`) & front exterior cockpit rim/tub (`CanopyFrameLegacy`).
    # Keep ONLY front pilot cockpit items in `Canopy`/`CanopyFrameLegacy` (hidden in hero pilot view)
    # and place rear observer cockpit rim/tub/windscreen into `ExteriorHideCap_rear` (visible from
    # pilot view over the shoulder, hidden cleanly in first-person Rear Gunner view!).
    front_ws_glass, front_ws_frames = build_front_windscreen(exterior, mats)
    front_ws_glass.name = "Canopy"

    front_coam = [i for i in d_grp["cockpit_coaming"] if i["ctr"].y >= -0.38]
    rear_coam = [i for i in d_grp["cockpit_coaming"] if i["ctr"].y < -0.38]
    front_tub = [i for i in d_grp["cockpit_tub"] if i["ctr"].y >= -0.38]
    rear_tub = [i for i in d_grp["cockpit_tub"] if i["ctr"].y < -0.38]
    front_det = [i for i in d_grp["cockpit_interior"] if i["ctr"].y >= -0.38]
    rear_det = [i for i in d_grp["cockpit_interior"] if i["ctr"].y < -0.38]

    legacy_parts = list(front_ws_frames)
    if front_coam:
        legacy_parts.append(make_mesh_from_islands("ExtFrontCoaming", front_coam, exterior, mats["leather"], decimate_ratio=0.25, split_angle_deg=45.0))
    if front_tub:
        legacy_parts.append(make_mesh_from_islands("ExtFrontTub", front_tub, exterior, mats["cockpit_dark"], decimate_ratio=0.35, split_angle_deg=45.0))
    if front_det:
        legacy_parts.append(make_mesh_from_islands("ExtFrontDetails", front_det, exterior, mats["cockpit_dark"], decimate_ratio=0.50, split_angle_deg=45.0))
    join_meshes("CanopyFrameLegacy", legacy_parts, exterior)

    rear_cap_extras: list[bpy.types.Object] = [
        make_mesh_from_islands(
            "RearWindscreenGlass", rear_ws_glass_isls, exterior, mats["glass"],
            split_angle_deg=180.0, recalc_normals=False,
        ),
    ]
    if d_grp["rear_ws_rim"]:
        rear_cap_extras.append(make_mesh_from_islands("RearWsRim", d_grp["rear_ws_rim"], exterior, mats["dark"], split_angle_deg=45.0))
    if rear_coam:
        rear_cap_extras.append(make_mesh_from_islands("ExtRearCoaming", rear_coam, exterior, mats["leather"], decimate_ratio=0.25, split_angle_deg=45.0))
    if rear_tub:
        rear_cap_extras.append(make_mesh_from_islands("ExtRearTub", rear_tub, exterior, mats["cockpit_dark"], decimate_ratio=0.35, split_angle_deg=45.0))
    if rear_det:
        rear_cap_extras.append(make_mesh_from_islands("ExtRearDetails", rear_det, exterior, mats["cockpit_dark"], decimate_ratio=0.50, split_angle_deg=45.0))

    # 12. Spec 0095 exterior rear observer scarf ring + aft-facing 7.62 mm ShKAS
    build_exterior_rear_shkas_mount(exterior, mats, extra_cap_parts=rear_cap_extras)

    # 13. Fixed undercarriage (GearMainL/R + GearOleoL/R + spinning GearWheelL/R) & fixed tail skid (GearTail)
    for side, suffix in (("l", "L"), ("r", "R")):
        tyre_pts = [p for isl in d_grp[f"tyre_{side}"] for p in isl["coords"]]
        wheel_center = Vector((
            0.5 * (min(p.x for p in tyre_pts) + max(p.x for p in tyre_pts)),
            0.5 * (min(p.y for p in tyre_pts) + max(p.y for p in tyre_pts)),
            0.5 * (min(p.z for p in tyre_pts) + max(p.z for p in tyre_pts)),
        ))
        wheel_r = 0.5 * (max(p.z for p in tyre_pts) - min(p.z for p in tyre_pts))
        print(f"[po2] GearMain{suffix} wheel_center=({wheel_center.x:.4f}, {wheel_center.y:.4f}, {wheel_center.z:.4f}) R={wheel_r:.4f} bottom_z={min(p.z for p in tyre_pts):.4f}")

        strut_isls = d_grp[f"gear_strut_{side}"] + (d_grp["gear_axle"] if side == "l" else [])
        strut_pts = [p for isl in strut_isls for p in isl["coords"]]
        gear_pivot = Vector((wheel_center.x, wheel_center.y, max(p.z for p in strut_pts)))
        gear_empty = empty(f"GearMain{suffix}", gear_pivot, exterior)

        strut_obj = make_mesh_from_islands(
            f"GearStruts{suffix}", strut_isls, exterior, mats["airframe"],
            pivot=gear_pivot, split_angle_deg=42.0,
        )
        parent_keep(strut_obj, gear_empty)

        oleo_empty = empty(f"GearOleo{suffix}", wheel_center, exterior)
        parent_keep(oleo_empty, gear_empty)

        wheel_empty = empty(f"GearWheel{suffix}", wheel_center, exterior)
        parent_keep(wheel_empty, oleo_empty)
        wheel_parts = [
            make_mesh_from_islands(f"Tyre{suffix}", d_grp[f"tyre_{side}"], exterior, mats["tyre"], pivot=wheel_center, decimate_ratio=0.34, split_angle_deg=45.0),
            make_mesh_from_islands(f"Hub{suffix}", d_grp[f"hub_{side}"], exterior, mats["metal_hub"], pivot=wheel_center, decimate_ratio=0.55, split_angle_deg=42.0),
        ]
        wheel_mesh = join_meshes(f"GearTyreHub{suffix}", wheel_parts, exterior)
        parent_keep(wheel_mesh, wheel_empty)

    # Fixed sprung tail skid (no tailwheel!)
    skid_pts = [p for isl in d_grp["tail_skid"] for p in isl["coords"]]
    tail_pivot = Vector((0.0, 0.5 * (min(p.y for p in skid_pts) + max(p.y for p in skid_pts)), max(p.z for p in skid_pts)))
    print(f"[po2] GearTail skid pivot=({tail_pivot.x:.4f}, {tail_pivot.y:.4f}, {tail_pivot.z:.4f}) bottom_z={min(p.z for p in skid_pts):.4f}")
    tail_empty = empty("GearTail", tail_pivot, exterior)
    skid_obj = make_mesh_from_islands(
        "GearTailSkid", d_grp["tail_skid"], exterior, mats["wood_skid"],
        pivot=tail_pivot, split_angle_deg=45.0,
    )
    parent_keep(skid_obj, tail_empty)

    # 14. Legacy fallback cockpit + DamageSmokeAnchor
    build_legacy_cockpit_fallback(cockpit, mats)
    empty("DamageSmokeAnchor", (0.0, 1.85, THRUST_Z + 0.02), exterior)

    # 15. Apply scale/rotation and pack unified 4K UVMap
    all_meshes = [o for o in collection_objects(exterior) + collection_objects(cockpit) if o.type == "MESH"]
    for obj in all_meshes:
        if obj.scale != Vector((1.0, 1.0, 1.0)) or obj.rotation_euler != Vector((0.0, 0.0, 0.0)):
            bpy.ops.object.select_all(action="DESELECT")
            obj.select_set(True)
            bpy.context.view_layer.objects.active = obj
            bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

    painted = textured_objects(collection_objects(exterior), "airframe")
    atlas_unwrap(painted, margin=0.0024)
    others = [obj for obj in all_meshes if obj not in painted]
    uv_unwrap_all(others)
    for obj in all_meshes:
        if obj.data.uv_layers:
            obj.data.uv_layers[0].name = "UVMap"

    # 16. Bake 2K AO + 4K geometry buffers and synthesize 4K PBR Night Witches skin
    if not fast:
        cache_dir = os.path.expanduser("~/.cache/iron-skies/po2/skin_bake")
        os.makedirs(cache_dir, exist_ok=True)
        bake_atlas_ao(painted, ao_path, size=2048)
        shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))
        bake_geometry_buffers(painted, cache_dir, size=4096)

        subprocess.run(
            [
                "python3",
                os.path.join(os.path.dirname(__file__), "build_po2_skin.py"),
                cache_dir,
                texture_dir,
            ],
            check=True,
        )

    if os.path.exists(ao_path):
        attach_occlusion(mats["airframe"], ao_path)
    for img in list(bpy.data.images):
        if img.filepath and os.path.exists(bpy.path.abspath(img.filepath)):
            try:
                img.unpack(method="REMOVE")
            except RuntimeError:
                pass
            img.reload()
            img.pack()

    # Strip temporary part_tag color attributes before saving/exporting GLB (avoid COLOR_0 bloat/tint)
    for obj in all_meshes:
        attr = obj.data.color_attributes.get("part_tag")
        if attr is not None:
            obj.data.color_attributes.remove(attr)

    # 17. Save .blend and export LOD0 GLB
    scene = bpy.context.scene
    scene["aircraft_id"] = AIRCRAFT_ID
    scene["display_name"] = "Polikarpov Po-2 (U-2VS)"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG"
    scene["model_variant"] = 'Po-2 / U-2VS ("White 18", 46th Guards Night Bomber Regt, 1943-44, CC0 mgg8 base)'

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = os.path.join(source_dir, f"{AIRCRAFT_ID}.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)

    glb_path = os.path.join(model_dir, f"{AIRCRAFT_ID}_lod0.glb")
    export_objs = collection_objects(exterior) + collection_objects(cockpit)
    export_glb(glb_path, export_objs)

    total_tris = 0
    for obj in export_objs:
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            total_tris += len(obj.data.loop_triangles)
    print(f"Wrote {glb_path} ({total_tris} tris)")
    print(f"Wrote {blend_path}")


if __name__ == "__main__":
    main()
