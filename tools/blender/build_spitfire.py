"""Build the showcase Spitfire LF Mk IXc exterior from the CC0 MH434 base mesh.

Reproducible pipeline:
  1. Imports the CC0 1.0 Spitfire LF Mk IXc MH434 mesh
     (`art/reference-models/spitfire-mk9-mh434-mgg8/source/supermarine-spitfire.glb`).
  2. Transforms from its three-point ground stance (-Y nose, +10.95 deg pitch)
     into the Iron Skies Blender frame (+Y nose, +X starboard, +Z up, origin at CoG).
  3. Strips the old MH434/ZD-B 3D decal geometry (~26.6k tris), separates every
     moving surface and landing gear assembly into contract nodes with exact
     hinge/strut pivots, slices the fuselage cleanly into FuselageFront /
     FuselageCenter / FuselageRear with seamless transferred normals, and applies
     per-part curvature-preserving decimation to hit the LOD0 budget (~52k tris).
  4. Packs all painted airframe surfaces into a single 4K UV atlas, bakes
     world-space AO and projected MK392 JE-J RAF Temperate Day Fighter camouflage
     (late May 1944, 144 RCAF Wing, pre-D-Day), and synthesises 4K photoreal PBR
     albedo / normal / ORM maps (panels, Dzus fasteners, flush/domed rivets,
     fabric rib tapes, subtle oil-canning, satin paint breakup, exhaust soot,
     oil streaks, and bare-aluminium edge wear) via `build_spitfire_skin.py`.

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_spitfire.py

Fast geometry-only test (skips 4K texture bakes):
    AIRCRAFT_FAST=1 flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_spitfire.py

Outputs:
    game/assets/aircraft/spitfire-mk9/model/spitfire-mk9_lod0.glb
    art/aircraft/spitfire-mk9/spitfire-mk9.blend
"""

from __future__ import annotations

import math
import os
import subprocess
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from aircraft_blueprint import Blueprint  # noqa: E402
from aircraft_common import (  # noqa: E402
    attach_occlusion,
    box,
    collection_objects,
    cylinder,
    cylinder_between,
    descendants,
    export_glb,
    gauge_needle,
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
from hinged_surface import rebuild_trailing_surface, section_leading_edges  # noqa: E402

# ---------------------------------------------------------------------------
# Authoritative dimensions & frame constants
# ---------------------------------------------------------------------------

SPAN = 11.23
SPAN_HALF = SPAN / 2.0
LENGTH = 9.47

# MH434 orientation parameters (measured in Phase 1 audit):
# Raw GLB faces -Y pitched nose-up 10.95 deg in three-point ground attitude.
MH434_PITCH_DEG = 10.95
# Model frame placement: nose at +4.28 m, thrust line at +0.23 m places the
# canopy opening directly over the fixed pilot eye (0, -0.05, 0.72) and puts
# the main/tail wheels cleanly on the runway plane without touching aircraft.json.
NOSE_Y = 4.28
THRUST_Z = 0.23
# Static oleo squat (m) applied to the lower main gear wheel/axle assembly so
# wheels sit cleanly on the tarmac in both Gallery and static runway rest.
MAIN_GEAR_STATIC_SQUAT_M = 0.20
TAIL_GEAR_STATIC_SQUAT_M = 0.06

# Fuselage cutaway slice planes (Blender Y) separating FuselageFront /
# FuselageCenter / FuselageRear so SetCockpitView(true) hides only the centre.
FUSELAGE_CUT_FRONT_Y = 0.90
FUSELAGE_CUT_REAR_Y = -0.80

# ---------------------------------------------------------------------------
# Compatibility exports for build_spitfire_cockpit.py (preserved until Phase 2)
# ---------------------------------------------------------------------------

SPINNER_TIP_Y = 4.37
BP = Blueprint("spitfire-mk9", nose_y=SPINNER_TIP_Y, thrust_z=0.25)


def _y(s: float) -> float:
    return SPINNER_TIP_Y - s


WINDSCREEN_S = 3.62
HOOD_FRONT_S = 4.08
HOOD_REAR_S = 4.68
CANOPY_TOP = BP.top_curve(radius=1)


def canopy_ring(y, width, top, base=0.60, count=21, exponent=2.4):
    """Half-superellipse canopy section used by build_spitfire_cockpit.py."""
    power = 2.0 / exponent
    ring = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        c = math.cos(theta)
        s = math.sin(theta)
        x = width * math.copysign(abs(c) ** power, c)
        z = base + (top - base) * (abs(s) ** power)
        ring.append((x, y, z))
    return ring


def canopy_profile(y: float) -> tuple[float, float]:
    """(half width, top z) of the canopy glazing at station y."""
    s = BP.s(y)
    top = CANOPY_TOP(y)
    if s < HOOD_FRONT_S:
        f = (s - WINDSCREEN_S) / (HOOD_FRONT_S - WINDSCREEN_S)
        width = 0.24 + 0.15 * math.sin(0.5 * math.pi * max(0.0, min(1.0, f)))
    else:
        f = (s - HOOD_FRONT_S) / (HOOD_REAR_S - HOOD_FRONT_S)
        width = (
            0.39
            + 0.035 * math.sin(math.pi * min(1.0, f))
            - 0.05 * max(0.0, f - 0.8) / 0.2
        )
    return width, top


# ---------------------------------------------------------------------------
# Helper utilities
# ---------------------------------------------------------------------------


def empty(name: str, location, collection):
    obj = bpy.data.objects.new(name, None)
    collection.objects.link(obj)
    obj.empty_display_type = "PLAIN_AXES"
    obj.empty_display_size = 0.18
    obj.location = location
    return obj


def parent_keep(child, parent):
    bpy.context.view_layer.update()
    child.parent = parent
    child.matrix_parent_inverse = parent.matrix_world.inverted()


def extract_islands(obj: bpy.types.Object, weld_dist: float = 0.0002):
    """Return topological connected components of *obj* after welding split seams.

    Each returned dict holds: verts_co, faces_idx, bounds (min, max, size, ctr),
    and palette_rgb (sampled from PaletteBaseColor if present).
    """
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    uv_layer = bm.loops.layers.uv.active
    if weld_dist > 0.0:
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld_dist)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    pal_img = bpy.data.images.get("PaletteBaseColor")
    pal_w = pal_img.size[0] if pal_img else 0
    pal_h = pal_img.size[1] if pal_img else 0
    pal_px = list(pal_img.pixels) if pal_img else None

    def sample_rgb(u: float, v: float):
        if not pal_px:
            return (0.5, 0.5, 0.5)
        ix = max(0, min(pal_w - 1, int(u * pal_w)))
        iy = max(0, min(pal_h - 1, int(v * pal_h)))
        k = (iy * pal_w + ix) * 4
        return (pal_px[k], pal_px[k + 1], pal_px[k + 2])

    visited = set()
    islands = []
    for v in bm.verts:
        if v.index in visited:
            continue
        stack = [v]
        comp_v = []
        comp_f = set()
        visited.add(v.index)
        while stack:
            cur = stack.pop()
            comp_v.append(cur)
            for e in cur.link_edges:
                other = e.other_vert(cur)
                if other.index not in visited:
                    visited.add(other.index)
                    stack.append(other)
            for f in cur.link_faces:
                comp_f.add(f.index)

        if not comp_f:
            continue
        vmap = {cv.index: i for i, cv in enumerate(comp_v)}
        coords = [cv.co.copy() for cv in comp_v]
        faces = []
        rgbs = []
        for fi in comp_f:
            f = bm.faces[fi]
            faces.append(tuple(vmap[fv.index] for fv in f.verts))
            if uv_layer and len(rgbs) < 8 and f.loops:
                uv = f.loops[0][uv_layer].uv
                rgbs.append(sample_rgb(uv.x, uv.y))

        lo = Vector((min(p.x for p in coords), min(p.y for p in coords), min(p.z for p in coords)))
        hi = Vector((max(p.x for p in coords), max(p.y for p in coords), max(p.z for p in coords)))
        sz = hi - lo
        ctr = (lo + hi) * 0.5
        avg_rgb = (
            sum(c[0] for c in rgbs) / len(rgbs) if rgbs else 0.5,
            sum(c[1] for c in rgbs) / len(rgbs) if rgbs else 0.5,
            sum(c[2] for c in rgbs) / len(rgbs) if rgbs else 0.5,
        )
        islands.append({
            "coords": coords,
            "faces": faces,
            "min": lo,
            "max": hi,
            "size": sz,
            "ctr": ctr,
            "n_faces": len(faces),
            "rgb": avg_rgb,
        })
    bm.free()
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
    z_shift: float = 0.0,
) -> bpy.types.Object:
    """Create a Blender mesh object from a list of island dicts."""
    pivot = Vector(pivot) if pivot is not None else Vector((0.0, 0.0, 0.0))
    verts = []
    faces = []
    offset = 0
    for isl in island_list:
        for p in isl["coords"]:
            verts.append((p.x - pivot.x, p.y - pivot.y, p.z + z_shift - pivot.z))
        for f in isl["faces"]:
            faces.append(tuple(i + offset for i in f))
        offset += len(isl["coords"])

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()

    # Ensure consistent outward normals.
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    obj.location = pivot
    if mat is not None:
        obj.data.materials.append(mat)

    # Apply smooth shading.
    if smooth:
        for poly in obj.data.polygons:
            poly.use_smooth = True

    # Apply curvature-preserving decimation when requested.
    if decimate_ratio < 0.999:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        mod = obj.modifiers.new("Decimate", "DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = decimate_ratio
        mod.use_collapse_triangulate = False
        bpy.ops.object.modifier_apply(modifier=mod.name)

    # Edge-split crisp creases cleanly (preserves smooth curvature on curved skin).
    if split_angle_deg is not None and split_angle_deg < 179.0:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        es = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        es.use_edge_angle = True
        es.split_angle = math.radians(split_angle_deg)
        es.use_edge_sharp = False
        bpy.ops.object.modifier_apply(modifier=es.name)

    return obj


def slice_fuselage(
    fuselage_obj: bpy.types.Object,
    y_front: float,
    y_rear: float,
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
):
    """Bisect *fuselage_obj* at y_front and y_rear into Front / Center / Rear
    while transferring smooth normals from the intact hull so the cuts are
    visually invisible."""
    # Keep intact copy as normal-transfer donor.
    donor = fuselage_obj.copy()
    donor.data = fuselage_obj.data.copy()
    donor.name = "FuselageNormalDonor"
    collection.objects.link(donor)

    def cut_segment(seg_name: str, y_lo: float | None, y_hi: float | None):
        bm = bmesh.new()
        bm.from_mesh(fuselage_obj.data)
        if y_hi is not None:
            geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
            bmesh.ops.bisect_plane(
                bm,
                geom=geom,
                plane_co=(0.0, y_hi, 0.0),
                plane_no=(0.0, 1.0, 0.0),
                clear_outer=True,
                clear_inner=False,
            )
        if y_lo is not None:
            geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
            bmesh.ops.bisect_plane(
                bm,
                geom=geom,
                plane_co=(0.0, y_lo, 0.0),
                plane_no=(0.0, -1.0, 0.0),
                clear_outer=True,
                clear_inner=False,
            )
        mesh = bpy.data.meshes.new(seg_name)
        bm.to_mesh(mesh)
        bm.free()
        for p in mesh.polygons:
            p.use_smooth = True
        seg = bpy.data.objects.new(seg_name, mesh)
        collection.objects.link(seg)
        seg.data.materials.append(mat)
        # Transfer split normals from intact hull so cut edges shade seamlessly.
        bpy.ops.object.select_all(action="DESELECT")
        seg.select_set(True)
        bpy.context.view_layer.objects.active = seg
        dt = seg.modifiers.new("SeamlessNormals", "DATA_TRANSFER")
        dt.object = donor
        dt.use_loop_data = True
        dt.data_types_loops = {"CUSTOM_NORMAL"}
        dt.loop_mapping = "POLYINTERP_NEAREST"
        bpy.ops.object.modifier_apply(modifier=dt.name)
        return seg

    front = cut_segment("FuselageFront", y_front, None)
    center = cut_segment("FuselageCenter", y_rear, y_front)
    rear = cut_segment("FuselageRear", None, y_rear)

    bpy.data.objects.remove(donor, do_unlink=True)
    bpy.data.objects.remove(fuselage_obj, do_unlink=True)
    return front, center, rear


def _bvh_from_faces(obj: bpy.types.Object, nz_min: float | None = None, nz_max: float | None = None) -> BVHTree:
    """Build a world-space BVHTree from faces of `obj` optionally filtered by face normal Z."""
    obj.data.calc_loop_triangles()
    mw = obj.matrix_world
    verts = [mw @ v.co for v in obj.data.vertices]
    tris: list[tuple[int, int, int]] = []
    for t in obj.data.loop_triangles:
        p0, p1, p2 = verts[t.vertices[0]], verts[t.vertices[1]], verts[t.vertices[2]]
        n = (p1 - p0).cross(p2 - p0)
        if n.length_squared < 1e-14:
            continue
        nz = n.normalized().z
        if nz_min is not None and nz < nz_min:
            continue
        if nz_max is not None and nz > nz_max:
            continue
        tris.append((t.vertices[0], t.vertices[1], t.vertices[2]))
    return BVHTree.FromPolygons(verts, tris, all_triangles=True)


def _orient_open_sheet(obj: bpy.types.Object, target_dir: Vector) -> None:
    """Ensure every face of an open single-sided sheet points along `target_dir`."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    flip = [f for f in bm.faces if f.normal.dot(target_dir) < 0.0]
    if flip:
        bmesh.ops.reverse_faces(bm, faces=flip)
        bm.to_mesh(obj.data)
        obj.data.update()
    bm.free()


def _build_tapered_rib(
    name: str,
    x_center: float,
    half_w: float,
    ys: list[float],
    z_bots: list[float],
    z_tops: list[float],
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
) -> bpy.types.Object:
    """Build a closed manifold tapered chordwise rib prism from `(y, z_bot, z_top)` stations."""
    m = len(ys)
    x0, x1 = x_center - half_w, x_center + half_w
    verts: list[tuple[float, float, float]] = []
    for y, zb, zt in zip(ys, z_bots, z_tops):
        verts.append((x0, y, zb))
        verts.append((x0, y, zt))
        verts.append((x1, y, zb))
        verts.append((x1, y, zt))
    faces: list[tuple[int, int, int, int]] = []
    for i in range(m - 1):
        b0, b1 = 4 * i, 4 * (i + 1)
        # Left (-X), Right (+X), Bottom (-Z), Top (+Z)
        faces.append((b0 + 0, b0 + 1, b1 + 1, b1 + 0))
        faces.append((b0 + 2, b1 + 2, b1 + 3, b0 + 3))
        faces.append((b0 + 0, b1 + 0, b1 + 2, b0 + 2))
        faces.append((b0 + 1, b0 + 3, b1 + 3, b1 + 1))
    # Front (i=0) and rear (i=m-1) end caps
    faces.append((0, 2, 3, 1))
    e = 4 * (m - 1)
    faces.append((e + 0, e + 1, e + 3, e + 2))
    return mesh_object(name, verts, faces, collection, mat, smooth=False)


def build_mh434_split_flap(
    suffix: str,
    sign: float,
    isls: list[dict],
    decimate: float,
    exterior: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
    fit_pivot_fn,
) -> tuple[bpy.types.Object, bpy.types.Object, list[bpy.types.Object]]:
    """Convert MH434's full-chord flap island into an authentic Spitfire split flap.

    - Upper trailing-edge skin (`WingFlapUpper_{L|R}`) stays FIXED on Wing (no hole
      through upper wing at 85 deg).
    - Lower panel (`FlapOuter_{L|R}`) becomes `FlapL`/`FlapR` pivoted on its lower-skin
      leading edge.
    - All internal RAF Interior Grey-Green structure (`FlapBack`, 6 tapered `FlapRib`s,
      `FlapBayCeiling`, `FlapBaySpar`, and 6 tapered `FlapBayRib`s) is sampled directly
      against BOTH the fixed upper skin BVH and lower flap skin BVH so every internal
      vertex stays strictly tucked inside the tapering airfoil wedge (>= 5 mm below
      `WingFlapUpper` and >= 1 mm above `FlapOuter`) — zero poke-through from cockpit
      or exterior views while revealing full internal cavity detail when deployed 85 deg.
    """
    raw = make_mesh_from_islands(
        f"FlapRaw_{suffix}",
        isls,
        exterior,
        mats["airframe"],
        pivot=Vector((0.0, 0.0, 0.0)),
        decimate_ratio=decimate,
        split_angle_deg=180.0,
    )
    bm_src = bmesh.new()
    bm_src.from_mesh(raw.data)
    bm_src.faces.ensure_lookup_table()
    lower_face_indices = {f.index for f in bm_src.faces if f.normal.z < -0.15}
    bm_src.free()

    # 1. Fixed upper trailing-edge skin (merged into Wing -> ExteriorStatic)
    upper_obj = raw.copy()
    upper_obj.data = raw.data.copy()
    upper_obj.name = f"WingFlapUpper_{suffix}"
    exterior.objects.link(upper_obj)
    bm_up = bmesh.new()
    bm_up.from_mesh(upper_obj.data)
    bm_up.faces.ensure_lookup_table()
    del_up = [f for f in bm_up.faces if f.index in lower_face_indices]
    if del_up:
        bmesh.ops.delete(bm_up, geom=del_up, context="FACES")
    bm_up.to_mesh(upper_obj.data)
    bm_up.free()
    upper_obj.data.update()

    # 2. Moving lower split-flap skin (outer face = airframe slot 0)
    bm_lo = bmesh.new()
    bm_lo.from_mesh(raw.data)
    bm_lo.faces.ensure_lookup_table()
    del_lo = [f for f in bm_lo.faces if f.index not in lower_face_indices]
    if del_lo:
        bmesh.ops.delete(bm_lo, geom=del_lo, context="FACES")
    bm_lo.verts.ensure_lookup_table()
    lo_world_pts = [v.co.copy() for v in bm_lo.verts]
    pivot = fit_pivot_fn(lo_world_pts)
    bm_lo.to_mesh(raw.data)
    bm_lo.free()
    raw.data.update()

    # Build world-space BVHs of pure upper skin (nz > 0.25) and lower skin (nz < -0.25)
    # BEFORE repivoting `raw` so all cavity queries run in exact world metres.
    bvh_up = _bvh_from_faces(upper_obj, nz_min=0.25)
    bvh_lo = _bvh_from_faces(raw, nz_max=-0.25)

    def sample_ul(x: float, y: float) -> tuple[float | None, float | None]:
        h_lo, _, _, _ = bvh_lo.ray_cast(Vector((x, y, -2.0)), Vector((0.0, 0.0, 1.0)), 4.0)
        h_up, _, _, _ = bvh_up.ray_cast(Vector((x, y, +2.0)), Vector((0.0, 0.0, -1.0)), 4.0)
        return (h_lo.z if h_lo is not None else None, h_up.z if h_up is not None else None)

    xs_all = [abs(p.x) for p in lo_world_pts]
    x_in, x_out = min(xs_all), max(xs_all)

    def station_chord_bounds(ax: float, min_thick: float, le_inset: float = 0.012) -> tuple[float, float]:
        """Return `(y_front, y_aft)` at span station `ax` where both skins exist and `zu - zl >= min_thick`."""
        xv = sign * ax
        band = [p for p in lo_world_pts if abs(p.x - xv) < 0.09]
        if not band:
            band = sorted(lo_world_pts, key=lambda p: abs(p.x - xv))[:16]
        y_hi_raw = max(p.y for p in band)
        y_lo_raw = min(p.y for p in band)
        # Scan from leading edge aft in 2 mm steps to find exact valid coverage interval
        n_scan = max(40, int(math.ceil((y_hi_raw - y_lo_raw) / 0.002)))
        y_valid_max: float | None = None
        y_valid_min: float | None = None
        for idx_s in range(n_scan + 1):
            yq = y_hi_raw - (y_hi_raw - y_lo_raw) * (idx_s / n_scan)
            zl, zu = sample_ul(xv, yq)
            if zl is not None and zu is not None and (zu - zl) >= min_thick:
                if y_valid_max is None:
                    y_valid_max = yq
                y_valid_min = yq
            elif y_valid_max is not None and idx_s > 6:
                # Airfoil tapers monotonically toward TE; stop once thickness drops below threshold
                break
        if y_valid_max is None or y_valid_min is None:
            return y_hi_raw - le_inset, y_lo_raw + 0.08
        y_front = max(y_valid_min + 0.02, y_valid_max - le_inset)
        y_aft = min(y_front - 0.02, y_valid_min + 0.004)
        return y_front, y_aft

    def sample_ul_strict(x: float, y: float) -> tuple[float, float]:
        zl, zu = sample_ul(x, y)
        if zl is not None and zu is not None:
            return zl, zu
        # Rare boundary fallback: tiny inward nudge along +Y
        for dy in (0.004, 0.010, -0.004, 0.020):
            zl2, zu2 = sample_ul(x, y + dy)
            if zl2 is not None and zu2 is not None:
                return zl2, zu2
        raise RuntimeError(f"Flap{suffix}: missing upper/lower skin hit at ({x:.3f}, {y:.3f})")

    # Shift outer lower skin into pivot-local space
    for v in raw.data.vertices:
        v.co -= pivot
    raw.location = pivot
    raw.name = f"FlapOuter_{suffix}"
    for p in raw.data.polygons:
        p.use_smooth = True

    # 3. Interior upper lining of the split flap (`FlapBack_{L|R}`)
    #    Sampled as a smooth airfoil-conforming surface stopped where airfoil thickness
    #    reaches 11 mm (~3-4 cm ahead of the razor TE), so it NEVER pokes through
    #    `WingFlapUpper` or Z-fights from the cockpit, yet covers ~93% of the deployed flap.
    n_bk_span = 24
    n_bk_ch = 7
    bk_verts: list[tuple[float, float, float]] = []
    bk_faces: list[tuple[int, int, int, int]] = []
    for i in range(n_bk_span + 1):
        ax = (x_in + 0.010) + (i / n_bk_span) * ((x_out - x_in) - 0.020)
        xv = sign * ax
        yf, ya = station_chord_bounds(ax, min_thick=0.012, le_inset=0.010)
        for j in range(n_bk_ch + 1):
            yq = yf - (yf - ya) * (j / n_bk_ch)
            zl, zu = sample_ul_strict(xv, yq)
            thick = max(0.010, zu - zl)
            z_bk = zl + min(0.004, 0.25 * thick)
            bk_verts.append((xv, yq, z_bk))
    stride_bk = n_bk_ch + 1
    for i in range(n_bk_span):
        for j in range(n_bk_ch):
            a0 = i * stride_bk + j
            a1 = a0 + 1
            b0 = (i + 1) * stride_bk + j
            b1 = b0 + 1
            bk_faces.append((a0, b0, b1, a1) if sign < 0 else (a0, a1, b1, b0))
    back_obj = mesh_object(f"FlapBack_{suffix}", bk_verts, bk_faces, exterior, mats["wheel_well"], smooth=True)
    _orient_open_sheet(back_obj, Vector((0.0, 0.0, 1.0)))

    flap_parts: list[bpy.types.Object] = [raw, back_obj]
    bay_parts: list[bpy.types.Object] = []

    # 4. 6 tapered airfoil-wedge ribs on the moving flap + 6 tapered ribs inside the wing bay
    n_rib_ch = 7
    rib_half_w = 0.006
    for k in range(6):
        frac = 0.08 + 0.84 * (k / 5.0)
        ax = x_in + frac * (x_out - x_in)
        xv = sign * ax

        # Moving flap rib (sits on FlapBack, strictly <= 36% of airfoil thickness -> >= 14 mm below upper skin)
        yf_r, ya_r = station_chord_bounds(ax, min_thick=0.022, le_inset=0.018)
        if yf_r - ya_r > 0.06:
            ys_r: list[float] = []
            zb_r: list[float] = []
            zt_r: list[float] = []
            for j in range(n_rib_ch):
                yq = yf_r - (yf_r - ya_r) * (j / (n_rib_ch - 1))
                zl_l, zu_l = sample_ul_strict(xv - rib_half_w, yq)
                zl_r, zu_r = sample_ul_strict(xv + rib_half_w, yq)
                zl = max(zl_l, zl_r)
                zu = min(zu_l, zu_r)
                thick = max(0.016, zu - zl)
                ys_r.append(yq)
                zb_r.append(zl + 0.0025)
                zt_r.append(min(zu - 0.012, zl + min(0.019, 0.36 * thick)))
            flap_parts.append(
                _build_tapered_rib(
                    f"FlapRib_{suffix}_{k}", xv, rib_half_w, ys_r, zb_r, zt_r, exterior, mats["wheel_well_rib"]
                )
            )

        # Fixed wing flap-bay rib (hangs from bay ceiling, strictly >= 8.5 mm below upper skin)
        yf_b, ya_b = station_chord_bounds(ax, min_thick=0.026, le_inset=0.020)
        if yf_b - ya_b > 0.06:
            ys_b: list[float] = []
            zb_b: list[float] = []
            zt_b: list[float] = []
            for j in range(n_rib_ch):
                yq = yf_b - (yf_b - ya_b) * (j / (n_rib_ch - 1))
                zl_l, zu_l = sample_ul_strict(xv - rib_half_w, yq)
                zl_r, zu_r = sample_ul_strict(xv + rib_half_w, yq)
                zl = max(zl_l, zl_r)
                zu = min(zu_l, zu_r)
                thick = max(0.020, zu - zl)
                z_top = zu - max(0.009, min(0.014, 0.19 * thick)) + 0.001
                z_bot = max(zl + 0.44 * thick, z_top - min(0.020, 0.28 * thick))
                z_bot = min(z_bot, z_top - 0.005)
                ys_b.append(yq)
                zb_b.append(z_bot)
                zt_b.append(z_top)
            bay_parts.append(
                _build_tapered_rib(
                    f"FlapBayRib_{suffix}_{k}", xv, rib_half_w, ys_b, zb_b, zt_b, exterior, mats["wheel_well_rib"]
                )
            )

    # 5. Curved airfoil-conforming FlapBayCeiling + forward FlapBaySpar bulkhead (RAF Interior Grey-Green)
    n_bay_span = 16
    n_bay_ch = 5
    bay_verts: list[tuple[float, float, float]] = []
    bay_faces: list[tuple[int, int, int, int]] = []
    spar_verts: list[tuple[float, float, float]] = []
    spar_faces: list[tuple[int, int, int, int]] = []
    for i in range(n_bay_span + 1):
        ax = (x_in + 0.012) + (i / n_bay_span) * ((x_out - x_in) - 0.024)
        xv = sign * ax
        yf_c, ya_c = station_chord_bounds(ax, min_thick=0.016, le_inset=0.015)
        for j in range(n_bay_ch + 1):
            yq = yf_c - (yf_c - ya_c) * (j / n_bay_ch)
            zl, zu = sample_ul_strict(xv, yq)
            thick = max(0.014, zu - zl)
            z_ceil = zu - max(0.009, min(0.014, 0.19 * thick))
            bay_verts.append((xv, yq, z_ceil))
            if j == 0:
                spar_verts.append((xv, yq, zl + 0.008))
                spar_verts.append((xv, yq, z_ceil))
    stride_bay = n_bay_ch + 1
    for i in range(n_bay_span):
        for j in range(n_bay_ch):
            a0 = i * stride_bay + j
            a1 = a0 + 1
            b0 = (i + 1) * stride_bay + j
            b1 = b0 + 1
            bay_faces.append((a0, a1, b1, b0) if sign < 0 else (a0, b0, b1, a1))
        s0, s1 = 2 * i, 2 * i + 1
        t0, t1 = 2 * (i + 1), 2 * (i + 1) + 1
        spar_faces.append((s0, s1, t1, t0) if sign > 0 else (s0, t0, t1, s1))
    ceil_obj = mesh_object(f"FlapBayCeiling_{suffix}", bay_verts, bay_faces, exterior, mats["wheel_well"], smooth=False)
    _orient_open_sheet(ceil_obj, Vector((0.0, 0.0, -1.0)))
    spar_obj = mesh_object(f"FlapBaySpar_{suffix}", spar_verts, spar_faces, exterior, mats["wheel_well"], smooth=False)
    _orient_open_sheet(spar_obj, Vector((0.0, -1.0, 0.0)))
    bay_parts.extend([ceil_obj, spar_obj])

    # 6. Built-in invariant check: EVERY internal vertex must clear WingFlapUpper by >= 5 mm
    #    and clear FlapOuter by >= 1 mm so internal structure can NEVER poke out in cockpit view.
    for part in flap_parts[1:] + bay_parts:
        mw = part.matrix_world
        for v in part.data.vertices:
            wp = mw @ v.co
            zl, zu = sample_ul(wp.x, wp.y)
            if zu is not None and (zu - wp.z) < 0.005:
                raise RuntimeError(
                    f"{part.name}: vertex ({wp.x:.3f},{wp.y:.3f},{wp.z:.3f}) clears WingFlapUpper by "
                    f"{(zu - wp.z) * 1000.0:.1f} mm (< 5.0 mm)"
                )
            if zl is not None and (wp.z - zl) < 0.001:
                raise RuntimeError(
                    f"{part.name}: vertex ({wp.x:.3f},{wp.y:.3f},{wp.z:.3f}) clears FlapOuter by "
                    f"{(wp.z - zl) * 1000.0:.1f} mm (< 1.0 mm)"
                )

    flap_obj = join_meshes(f"Flap{suffix}", flap_parts, exterior)
    return flap_obj, upper_obj, bay_parts


def rebuild_mh434_ailerons(
    wing_obj: bpy.types.Object,
    wing_isls: list[dict],
    ail_isls_l: list[dict],
    ail_isls_r: list[dict],
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
) -> tuple[list[bpy.types.Object], dict]:
    """Replace MH434's aileron islands with straight-hinged ailerons (Mk IX and Mk XIV).

    MH434 cuts its ailerons at a constant fraction of the elliptical chord, so their
    leading edge bows 73 mm aft of a straight line over 2.28 m; the islands were also
    collapse-decimated to 14 % (93 non-manifold edges). A rigid aileron turns about a
    straight hinge, so the bowed nose dipped into the wing at mid-span and stood out
    at the ends whenever it deflected. The real Spitfire aileron has a straight hinge
    line and an elliptical trailing edge, so the new leading edge is the straight line
    through MH434's root and tip leading edges (the original bows aft of it), and the
    surface is re-lofted from the undecimated wing + aileron envelope.
    """
    env_wing = make_mesh_from_islands("EnvWing", wing_isls, collection, None, split_angle_deg=180.0)
    coves: list[bpy.types.Object] = []
    results: dict = {}
    for suffix, side, isls in (("L", -1.0, ail_isls_l), ("R", 1.0, ail_isls_r)):
        env_ail = make_mesh_from_islands(f"EnvAileron{suffix}", isls, collection, None, split_angle_deg=180.0)
        xs_abs = [abs(p.x) for isl in isls for p in isl["coords"]]
        x_root, x_tip = min(xs_abs), max(xs_abs)
        # Leading edge at 4 % / 96 % of the span (clear of the rounded end caps), extended.
        s0 = x_root + 0.04 * (x_tip - x_root)
        s1 = x_root + 0.96 * (x_tip - x_root)
        le0, le1 = section_leading_edges([env_ail], [side * s0, side * s1])
        slope = (le1 - le0) / (s1 - s0)
        res = rebuild_trailing_surface(
            f"Aileron{suffix}", side, x_root, x_tip,
            le0 + slope * (x_root - s0), le0 + slope * (x_tip - s0),
            [wing_obj], [env_wing, env_ail], collection, mat,
            cove_name=f"WingCove{suffix}", n_span=14, n_chord=9,
        )
        coves.append(res.cove)
        results[suffix] = res
        bpy.data.objects.remove(env_ail, do_unlink=True)
    bpy.data.objects.remove(env_wing, do_unlink=True)
    return coves, results


# ---------------------------------------------------------------------------
# Island classification for MH434
# ---------------------------------------------------------------------------


def classify_aerial_mast(islands: list[dict]) -> dict[str, list[dict]]:
    """Classify every topological island of MH434's `aerial_mast` mesh."""
    groups: dict[str, list[dict]] = {
        "fuselage": [],
        "wings": [],
        "tailplane": [],
        "flap_l": [],
        "flap_r": [],
        "aileron_l": [],
        "aileron_r": [],
        "elevator_l": [],
        "elevator_r": [],
        "rudder": [],
        "fin": [],
        "fillets": [],
        "canopy_frames": [],
        "hood_frames": [],
        "rad_flap_l": [],
        "rad_flap_r": [],
        "gear_door_l": [],
        "gear_door_r": [],
        "details_painted": [],
        "aerial_mast": [],
        "cockpit_door": [],
    }
    for isl in islands:
        nf = isl["n_faces"]
        ctr = isl["ctr"]
        lo = isl["min"]
        hi = isl["max"]
        sz = isl["size"]

        # Main fuselage hull
        if sz.y > 7.5 and sz.x < 1.2:
            groups["fuselage"].append(isl)
        # Main wing
        elif sz.x > 10.0:
            groups["wings"].append(isl)
        # Horizontal tailplane
        elif sz.x > 2.8 and ctr.y < -3.0:
            groups["tailplane"].append(isl)
        # Flaps (|x| 0.44..2.95, y -0.27..0.48)
        elif sz.x > 2.3 and ctr.y < 0.6 and ctr.y > -0.6:
            if ctr.x < 0:
                groups["flap_l"].append(isl)
            else:
                groups["flap_r"].append(isl)
        # Ailerons (|x| 3.0..5.28)
        elif sz.x > 2.0 and abs(ctr.x) > 3.5:
            if ctr.x < 0:
                groups["aileron_l"].append(isl)
            else:
                groups["aileron_r"].append(isl)
        # Elevators (|x| 0.16..1.50, y < -4.0)
        elif sz.x > 1.1 and ctr.y < -4.0 and abs(ctr.x) > 0.3:
            if ctr.x < 0:
                groups["elevator_l"].append(isl)
            else:
                groups["elevator_r"].append(isl)
        # Rudder + upper horn balance (y < -4.1, z > 0.0, |ctr.x| < 0.1)
        elif ctr.y < -4.4 and hi.z > 1.2 and abs(ctr.x) < 0.1:
            groups["rudder"].append(isl)
        # Vertical fin
        elif ctr.y < -3.0 and hi.z > 1.2 and sz.y > 0.9 and abs(ctr.x) < 0.1:
            groups["fin"].append(isl)
        # Wing-root fillets
        elif sz.y > 2.5 and 0.2 < abs(ctr.x) < 0.6 and ctr.y > 0.0:
            groups["fillets"].append(isl)
        # Main gear leg fairing doors (small, z < -0.75)
        elif nf <= 40 and lo.z < -0.75:
            if ctr.x < 0:
                groups["gear_door_l"].append(isl)
            else:
                groups["gear_door_r"].append(isl)
        # Twin underwing radiator exit shutters (|x| ~ 1.10, y ~ -0.03, z ~ -0.53, 12 faces)
        elif nf <= 30 and 0.85 < abs(ctr.x) < 1.35 and -0.18 < ctr.y < 0.12 and -0.60 < ctr.z < -0.45:
            if ctr.x < 0:
                groups["rad_flap_l"].append(isl)
            else:
                groups["rad_flap_r"].append(isl)
        # Sliding canopy hood rear bow (y ~ -0.253, z > 0.50, |x| < 0.40)
        elif lo.z > 0.48 and -0.28 <= ctr.y < -0.22 and hi.z > 0.90 and abs(ctr.x) < 0.40:
            groups["hood_frames"].append(isl)
        # Canopy frames, windscreen frames, mirror stem & housing (z > 0.48, -0.25 < y < 0.88)
        elif (
            lo.z > 0.48
            and -0.25 <= ctr.y <= 0.88
            and abs(ctr.x) < 0.40
            and not (ctr.y < -0.35)  # exclude rear tracks & mast
        ):
            # Sliding hood front bow (y ~ 0.284) and lower sliding side rails (y ~ 0.02, z < 0.56)
            is_hood_front_bow = 0.25 <= ctr.y <= 0.295 and hi.z > 0.90
            is_hood_side_rail = ctr.y < 0.25 and hi.z < 0.58 and abs(ctr.x) > 0.25
            if is_hood_front_bow or is_hood_side_rail:
                groups["hood_frames"].append(isl)
            else:
                groups["canopy_frames"].append(isl)
        # Port cockpit entry door panel outline (x < -0.30, -0.2 < y < 0.3, z 0.15..0.52)
        elif ctr.x < -0.30 and -0.25 < ctr.y < 0.30 and 0.15 < ctr.z < 0.50:
            groups["cockpit_door"].append(isl)
        # Dorsal VHF aerial mast (x ~ 0, y in [-1.10, -0.78], z_max > 1.35) -> ExteriorHardware
        elif abs(ctr.x) < 0.06 and -1.10 < ctr.y < -0.78 and hi.z > 1.35:
            groups["aerial_mast"].append(isl)
        else:
            # Cannon blisters, cannon fairings, outboard stubs, chin carb
            # intake, twin radiator baths + shutters, tailwheel fairing, nose
            # fuel cap, rear canopy tracks.
            groups["details_painted"].append(isl)

    return groups


def seat_fuel_cap(details: bpy.types.Object) -> None:
    """Let the upper-tank filler cap follow the cowling, 0.5 mm proud.

    In the source mesh it is a flat disc up to 13 mm above the curved cowling. From the pilot's eye,
    2-3 cm higher, that was a black bar on the horizon behind the gunsight. Call it after the UV
    unwrap and the bakes: moving vertices before them repacks the whole atlas.
    """
    from mathutils.bvhtree import BVHTree

    hull = bpy.data.objects["FuselageFront"]
    points = [hull.matrix_world @ v.co for v in hull.data.vertices]
    tree = BVHTree.FromPolygons(points, [tuple(p.vertices) for p in hull.data.polygons])
    to_local = details.matrix_world.inverted()

    def on_cap(point: Vector) -> bool:
        return abs(point.x) < 0.05 and 1.10 < point.y < 1.22 and point.z > 0.68

    # One extra cut: the long centre-to-rim triangles would sag 1.3 mm below the curved cowling.
    bm = bmesh.new()
    bm.from_mesh(details.data)
    edges = [e for e in bm.edges if all(on_cap(details.matrix_world @ v.co) for v in e.verts)]
    bmesh.ops.subdivide_edges(bm, edges=edges, cuts=1, use_grid_fill=True)
    bm.to_mesh(details.data)
    bm.free()
    moved = 0
    for vertex in details.data.vertices:
        world = details.matrix_world @ vertex.co
        if on_cap(world):
            skin = tree.ray_cast(Vector((world.x, world.y, 1.5)), Vector((0.0, 0.0, -1.0)))[0]
            world.z = skin.z + (0.0005 if world.z > 0.703 else -0.008)
            vertex.co = to_local @ world
            moved += 1
    if not moved:
        raise RuntimeError("fuel filler cap not found on the cowling")
    details.data.update()


def classify_bfp(islands: list[dict]) -> dict[str, list[dict]]:
    """Classify every topological island of MH434's `blind_flying_panel` mesh."""
    groups: dict[str, list[dict]] = {
        "drop_decals": [],
        "prop_blades": [],
        "spinner_cone": [],
        "spinner_back": [],
        "exhaust_pipes": [],
        "exhaust_bores": [],
        "gun_barrels": [],
        "gun_ports": [],
        "gear_main_l_tyre": [],
        "gear_main_r_tyre": [],
        "gear_main_l_hub": [],
        "gear_main_r_hub": [],
        "gear_main_l_strut": [],
        "gear_main_r_strut": [],
        "gear_main_l_dark": [],
        "gear_main_r_dark": [],
        "gear_tail_tyre": [],
        "gear_tail_hub": [],
        "gear_tail_strut": [],
        "pitot_and_aerial": [],
        "radiator_matrices": [],
        "mirror_glass": [],
        "cockpit_interior_ext": [],
        "cockpit_leather": [],
        "cockpit_dark": [],
        "cockpit_dials": [],
        "aft_quarter_glass": [],
    }

    for isl in islands:
        nf = isl["n_faces"]
        ctr = isl["ctr"]
        lo = isl["min"]
        hi = isl["max"]
        sz = isl["size"]
        rgb = isl["rgb"]

        # 1. Old MH434 / ZD-B 3D marking decals -> DROP!
        # Fuselage roundels, upper/lower wing roundels, fin flashes, ZD-B & MH434 letters
        is_wing_roundel = abs(ctr.x) > 2.5 and sz.x > 0.7 and sz.y > 0.7 and nf > 2500
        is_fuse_roundel = abs(ctr.x) > 0.15 and -2.2 < ctr.y < -1.0 and sz.y > 0.8 and nf > 3000
        is_fin_flash = abs(ctr.x) < 0.08 and ctr.y < -3.8 and hi.z > 1.2 and nf > 900
        is_code_letter = (
            abs(ctr.x) > 0.18
            and ctr.y < -0.4
            and sz.x < 0.13
            and 0.25 < sz.z < 0.65
            and (
                (rgb[0] > 0.65 and rgb[1] > 0.65)  # Sky ZD-B
                or (rgb[0] < 0.15 and rgb[1] < 0.15 and ctr.y < -2.5)  # Black MH434
            )
        )
        if is_wing_roundel or is_fuse_roundel or is_fin_flash or is_code_letter:
            groups["drop_decals"].append(isl)
            continue

        # 2. Propeller blades (4 large blades at y ~ 3.82)
        if ctr.y > 3.5 and (sz.x > 1.0 or sz.z > 1.0):
            groups["prop_blades"].append(isl)
            continue

        # 3. Spinner cone & backplate
        if ctr.y > 3.6 and abs(ctr.x) < 0.1 and sz.x > 0.5:
            if sz.y > 0.2:
                groups["spinner_cone"].append(isl)
            else:
                groups["spinner_back"].append(isl)
            continue

        # 4. Exhaust pipes, shrouds, and hollow bores (y 2.2..3.45, |x| 0.25..0.45, z 0.30..0.44)
        if 2.25 < ctr.y < 3.45 and 0.25 < abs(ctr.x) < 0.45 and 0.30 < ctr.z < 0.45:
            if rgb[0] < 0.08:
                groups["exhaust_bores"].append(isl)
            else:
                groups["exhaust_pipes"].append(isl)
            continue

        # 5. Cannon barrels & wing gun ports
        if abs(ctr.x) > 1.7 and ctr.y > 1.9 and sz.y < 0.6:
            if abs(ctr.x) < 2.0 and sz.y > 0.2:
                groups["gun_barrels"].append(isl)
            else:
                groups["gun_ports"].append(isl)
            continue

        # 6. Main landing gear L / R (y 1.3..2.2, z < -0.3, |x| > 0.5)
        if 1.3 < ctr.y < 2.2 and lo.z < -0.7 and abs(ctr.x) > 0.5:
            side = "l" if ctr.x < 0 else "r"
            if nf >= 2000:
                groups[f"gear_main_{side}_tyre"].append(isl)
            elif rgb[0] < 0.15:
                groups[f"gear_main_{side}_dark"].append(isl)
            elif abs(ctr.x) > 0.80:
                groups[f"gear_main_{side}_hub"].append(isl)
            else:
                groups[f"gear_main_{side}_strut"].append(isl)
            continue

        # 7. Tail landing gear (y < -4.2, z < -0.1, |x| < 0.15)
        if ctr.y < -4.2 and lo.z < -0.15 and abs(ctr.x) < 0.15:
            if nf >= 2000:
                groups["gear_tail_tyre"].append(isl)
            elif nf >= 400:
                groups["gear_tail_hub"].append(isl)
            else:
                groups["gear_tail_strut"].append(isl)
            continue

        # 8. Pitot tube (port wing x ~ -4.15) & ventral whip aerial (y ~ -1.85, z ~ -0.52)
        if abs(ctr.x) > 4.0 or (ctr.y < -1.5 and ctr.z < -0.35):
            groups["pitot_and_aerial"].append(isl)
            continue

        # 9. Radiator interior matrices (|x| ~ 1.1, z ~ -0.42)
        if 0.8 < abs(ctr.x) < 1.4 and -0.1 < ctr.y < 1.3 and ctr.z < -0.25:
            groups["radiator_matrices"].append(isl)
            continue

        # 10. Rear-view mirror glass (y ~ 0.31, z ~ 1.05)
        if ctr.z > 0.98 and 0.2 < ctr.y < 0.45:
            groups["mirror_glass"].append(isl)
            continue

        # 11. Aft cockpit side vision quarter-windows (y ~ -0.49, z ~ 0.68, |x| ~ 0.26)
        if -0.65 < ctr.y < -0.30 and 0.58 < ctr.z < 0.78 and 0.20 < abs(ctr.x) < 0.32:
            groups["aft_quarter_glass"].append(isl)
            continue

        # 12. Exterior-visible cockpit interior props (tub, seat, headrest, coaming, panel, stick)
        if rgb[0] > 0.75 and rgb[1] > 0.75 and sz.y < 0.02:
            groups["cockpit_dials"].append(isl)
        elif rgb[0] > 0.25 and rgb[1] < 0.22 and rgb[2] < 0.18:
            groups["cockpit_leather"].append(isl)
        elif rgb[0] < 0.18 and rgb[1] < 0.18:
            groups["cockpit_dark"].append(isl)
        else:
            groups["cockpit_interior_ext"].append(isl)

    return groups


# ---------------------------------------------------------------------------
# Fallback legacy cockpit (for --legacy-cockpit compatibility)
# ---------------------------------------------------------------------------


def build_legacy_cockpit_fallback(cockpit_col, mats):
    """Lightweight fallback cockpit tub + 7 live needles for --legacy-cockpit."""
    root = empty("CockpitInterior", (0.0, 0.0, 0.0), cockpit_col)
    parts = [
        box("LegacyFloor", (0.0, 0.05, -0.15), (0.62, 1.05, 0.04), cockpit_col, mats["interior"]),
        box("LegacyPanel", (0.0, 0.56, 0.44), (0.52, 0.04, 0.32), cockpit_col, mats["cockpit_dark"]),
        box("LegacySeat", (0.0, -0.18, 0.26), (0.38, 0.06, 0.46), cockpit_col, mats["leather"]),
    ]
    static = join_meshes("CockpitStatic", parts, cockpit_col)
    parent_keep(static, root)
    needles = [
        ("NeedleAirspeed", (-0.11, 0.535, 0.51), 0.024),
        ("NeedleAltimeter", (0.00, 0.535, 0.51), 0.024),
        ("NeedleRpm", (0.11, 0.535, 0.51), 0.024),
        ("NeedleManifold", (-0.11, 0.535, 0.42), 0.022),
        ("NeedleCoolant", (0.00, 0.535, 0.42), 0.022),
        ("NeedleFuel", (0.11, 0.535, 0.42), 0.022),
        ("NeedleOil", (0.18, 0.535, 0.42), 0.018),
    ]
    for nname, pos, length in needles:
        nd = gauge_needle(nname, pos, length, cockpit_col, mats["needle"])
        parent_keep(nd, root)
    return root


# ---------------------------------------------------------------------------
# Materials
# ---------------------------------------------------------------------------


def create_materials(texture_dir: str) -> dict[str, bpy.types.Material]:
    paint_path = os.path.join(texture_dir, "spitfire_paint_albedo.png")
    normal_path = os.path.join(texture_dir, "spitfire_camo_normal.png")
    orm_path = os.path.join(texture_dir, "spitfire_camo_orm.png")

    # Ensure placeholder images exist before bake overwrites them.
    if not os.path.exists(paint_path):
        import shutil
        src = os.path.join(texture_dir, "spitfire_camo_albedo.png")
        if os.path.exists(src):
            shutil.copyfile(src, paint_path)

    airframe = image_material(
        "airframe",
        paint_path,
        normal_path,
        roughness=1.0,  # Driven directly by ORM green channel
        metallic=1.0,   # Driven directly by ORM blue channel
        uv_scale=1.0,
        orm_path=orm_path,
    )
    # Set normal strength to crisp realistic relief (not exaggerated plastic bump).
    tree = airframe.node_tree
    for node in tree.nodes:
        if node.type == "NORMAL_MAP":
            node.inputs["Strength"].default_value = 0.85

    return {
        "airframe": airframe,
        "prop_blade": material("prop_blade", (0.026, 0.027, 0.029), roughness=0.38, metallic=0.08),
        "tip_yellow": material("tip_yellow", (0.64, 0.36, 0.032), roughness=0.44, metallic=0.02),
        "hot_steel": material("hot_steel", (0.088, 0.056, 0.044), roughness=0.56, metallic=0.72),
        "exhaust_bore": material("exhaust_bore", (0.008, 0.008, 0.009), roughness=0.95, metallic=0.0),
        "gun_metal": material("gun_metal", (0.055, 0.058, 0.064), roughness=0.38, metallic=0.82),
        "metal_strut": material("metal_strut", (0.42, 0.44, 0.45), roughness=0.34, metallic=0.78),
        "metal_hub": material("metal_hub", (0.34, 0.36, 0.37), roughness=0.40, metallic=0.74),
        "chrome": material("chrome", (0.76, 0.78, 0.80), roughness=0.14, metallic=0.95),
        "tyre": material("tyre", (0.032, 0.031, 0.030), roughness=0.84, metallic=0.0),
        "tyre_tread": material("tyre_tread", (0.060, 0.056, 0.049), roughness=0.93, metallic=0.0),
        "wheel_well": material("wheel_well", (0.105, 0.138, 0.090), roughness=0.68, metallic=0.14, double_sided=True),
        "wheel_well_rib": material("wheel_well_rib", (0.145, 0.175, 0.125), roughness=0.56, metallic=0.30, double_sided=True),
        "hydraulic_brass": material("hydraulic_brass", (0.36, 0.21, 0.075), roughness=0.38, metallic=0.78),
        "dark": material("dark", (0.032, 0.034, 0.036), roughness=0.68, metallic=0.20),
        "rad_core": material("rad_core", (0.042, 0.040, 0.036), roughness=0.72, metallic=0.45, double_sided=True),
        "glass": material(
            "glass",
            (0.62, 0.74, 0.74),
            roughness=0.06,
            metallic=0.04,
            alpha=0.15,
            double_sided=True,
        ),
        "aft_glass": material(
            "aft_glass",
            (0.05, 0.07, 0.07),
            roughness=0.08,
            metallic=0.12,
        ),
        "port_lens": material("port_lens", (0.42, 0.014, 0.010), roughness=0.12, metallic=0.15),
        "starboard_lens": material("starboard_lens", (0.012, 0.28, 0.095), roughness=0.12, metallic=0.15),
        "tail_lens": material("tail_lens", (0.85, 0.84, 0.78), roughness=0.12, metallic=0.10),
        "interior": material("interior", (0.085, 0.11, 0.072), roughness=0.74, metallic=0.06),
        "cockpit_dark": material("cockpit_dark", (0.018, 0.019, 0.018), roughness=0.78, metallic=0.08),
        "leather": material("leather", (0.075, 0.032, 0.018), roughness=0.66, metallic=0.02),
        "gauge_face": material("gauge_face", (0.45, 0.44, 0.40), roughness=0.55, metallic=0.05),
        "needle": material("needle", (0.82, 0.82, 0.76), roughness=0.45, metallic=0.10),
    }


# ---------------------------------------------------------------------------
# Main build pipeline
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Detailed wheel-well interiors & main undercarriage hardware (r2 step 3)
# ---------------------------------------------------------------------------


def _wing_surface_z(bvh, x: float, y: float) -> tuple[float, float]:
    """Return (lower_z, upper_z) of the wing at (x, y) via BVH raycast."""
    h_lo, _, _, _ = bvh.ray_cast(Vector((x, y, -2.0)), Vector((0.0, 0.0, 1.0)), 4.0)
    h_hi, _, _, _ = bvh.ray_cast(Vector((x, y, 2.0)), Vector((0.0, 0.0, -1.0)), 4.0)
    z_lo = h_lo.z if h_lo is not None else -0.30
    z_hi = h_hi.z if h_hi is not None else -0.02
    return z_lo, z_hi


def carve_and_build_wheel_wells(
    wing_obj: bpy.types.Object, mats: dict[str, bpy.types.Material], exterior: bpy.types.Collection
) -> list[bpy.types.Object]:
    """Carve recessed Spitfire Mk IX circular wheel bays + leg troughs cleanly into
    the lower wing skin via bmesh face removal + recessed bay liner, and construct
    internal ribs, main-spar web, retract jack, and hydraulic lines strictly inside
    the wing envelope [z_lo + 0.02, z_hi - 0.07]."""
    from mathutils.bvhtree import BVHTree

    wing_obj.data.calc_loop_triangles()
    w_verts = [wing_obj.matrix_world @ v.co for v in wing_obj.data.vertices]
    w_tris = [tuple(t.vertices) for t in wing_obj.data.loop_triangles]
    bvh = BVHTree.FromPolygons(w_verts, w_tris, all_triangles=True)

    well_parts: list[bpy.types.Object] = []

    # 1. Subdivide lower-wing faces in the wheel-well footprint once, then remove
    #    the lower-skin triangles inside the circular bay + leg trough so the
    #    recessed well interior is genuinely open and visible from underneath!
    bm = bmesh.new()
    bm.from_mesh(wing_obj.data)
    bm.faces.ensure_lookup_table()

    def _in_well_footprint(x: float, y: float, pad: float = 0.0) -> bool:
        ax = abs(x)
        if math.hypot(ax - 1.54, y - 1.62) < (0.285 + pad):
            return True
        # Inboard leg retract trough from pivot (|x|=0.64, y=1.50) to circular bay (|x|=1.32, y=1.60)
        if (0.64 - pad) < ax < (1.36 + pad):
            y_mid = 1.50 + 0.147 * (ax - 0.64)
            if abs(y - y_mid) < (0.095 + pad):
                return True
        return False

    # Subdivide lower-wing edges near the bay perimeter for a crisp opening
    sub_edges = set()
    for f in bm.faces:
        if f.normal.z >= -0.35:
            continue
        ctr = f.calc_center_median()
        if _in_well_footprint(ctr.x, ctr.y, pad=0.14):
            for e in f.edges:
                sub_edges.add(e)
    if sub_edges:
        bmesh.ops.subdivide_edges(bm, edges=list(sub_edges), cuts=1, use_grid_fill=True)
        bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.faces.ensure_lookup_table()

    del_faces = []
    for f in bm.faces:
        if f.normal.z >= -0.35:
            continue
        ctr = f.calc_center_median()
        if _in_well_footprint(ctr.x, ctr.y, pad=-0.005):
            del_faces.append(f)
    if del_faces:
        bmesh.ops.delete(bm, geom=del_faces, context="FACES")
    bm.to_mesh(wing_obj.data)
    bm.free()
    wing_obj.data.update()

    for sign, sfx in ((-1.0, "L"), (1.0, "R")):
        cx, cy, rad = sign * 1.54, 1.62, 0.295
        z_lo_c, z_hi_c = _wing_surface_z(bvh, cx, cy)
        # Keep bay ceiling safely 7.5 cm below the upper wing skin (zero poke-through!)
        bay_roof_z = min(z_hi_c - 0.075, z_lo_c + 0.155)

        # 2. Recessed circular wheel-bay cylindrical wall + domed roof + lip flange
        n_seg = 24
        liner_verts = []
        liner_faces = []
        roof_verts = []
        lip_verts = []
        lip_faces = []
        for i in range(n_seg):
            ang = math.tau * i / n_seg
            px = cx + rad * math.cos(ang)
            py = cy + rad * math.sin(ang)
            zlo, zhi = _wing_surface_z(bvh, px, py)
            z_bot = zlo - 0.002  # sits flush on lower wing opening rim
            z_top = min(zhi - 0.075, zlo + 0.155)
            liner_verts.append((px, py, z_bot))
            liner_verts.append((px, py, z_top))
            roof_verts.append((px, py, z_top))
            # Outer lip collar (3.5 cm wide) neatly hides any jagged wing-cut triangles
            px_o = cx + (rad + 0.036) * math.cos(ang)
            py_o = cy + (rad + 0.036) * math.sin(ang)
            zlo_o, _ = _wing_surface_z(bvh, px_o, py_o)
            lip_verts.append((px, py, z_bot - 0.003))
            lip_verts.append((px_o, py_o, zlo_o - 0.003))

        for i in range(n_seg):
            ni = (i + 1) % n_seg
            ang_mid = math.tau * (i + 0.5) / n_seg
            px_m = cx + rad * math.cos(ang_mid)
            py_m = cy + rad * math.sin(ang_mid)
            # Leave opening on inboard side where leg retract trough joins circular bay
            in_trough_gap = (
                (sign > 0 and px_m < cx - 0.16 and 1.47 < py_m < 1.72)
                or (sign < 0 and px_m > cx + 0.16 and 1.47 < py_m < 1.72)
            )
            a0, a1 = 2 * i, 2 * i + 1
            b0, b1 = 2 * ni, 2 * ni + 1
            if not in_trough_gap:
                # Normals facing INWARD into the wheel bay
                liner_faces.append((a0, a1, b1, b0))
                lip_faces.append((a0, b0, b1, a1))

        # Roof fan (facing downward -Z into the open bay)
        roof_idx_start = len(liner_verts)
        liner_verts.append((cx, cy, bay_roof_z + 0.012))  # gentle dome center
        for v in roof_verts:
            liner_verts.append(v)
        for i in range(n_seg):
            ni = (i + 1) % n_seg
            liner_faces.append((roof_idx_start, roof_idx_start + 1 + ni, roof_idx_start + 1 + i))

        well_parts.append(mesh_object(f"WheelWellLiner_{sfx}", liner_verts, liner_faces, exterior, mats["wheel_well"], smooth=True))
        well_parts.append(mesh_object(f"WheelWellRim_{sfx}", lip_verts, lip_faces, exterior, mats["wheel_well_rib"], smooth=False))

        # 3. Recessed inboard leg retract trough box (roof + front wall + rear spar wall)
        #    Strictly recessed UPWARD from zlo into the wing!
        t_x0, t_x1 = sign * 0.64, sign * 1.36
        t_y0_a, t_y0_b = 1.40, 1.60
        t_y1_a, t_y1_b = 1.50, 1.70
        corners_2d = [(t_x0, t_y0_a), (t_x1, t_y1_a), (t_x1, t_y1_b), (t_x0, t_y0_b)]
        if sign < 0:
            corners_2d = list(reversed(corners_2d))
        tb_v, tt_v = [], []
        for px, py in corners_2d:
            zlo, zhi = _wing_surface_z(bvh, px, py)
            tb_v.append((px, py, zlo - 0.002))
            tt_v.append((px, py, min(zhi - 0.080, zlo + 0.135)))
        t_verts = tb_v + tt_v
        # Roof + front + rear + inboard end wall (skip outboard opening into circular bay!)
        t_faces = [
            (7, 6, 5, 4),  # roof facing -Z
            (0, 4, 5, 1),  # side 0-1
            (2, 6, 7, 3),  # side 2-3
        ]
        # Close inboard end wall only (at |x|=0.64)
        if sign > 0:
            t_faces.append((3, 7, 4, 0))
        else:
            t_faces.append((1, 5, 6, 2))
        well_parts.append(mesh_object(f"WheelWellTrough_{sfx}", t_verts, t_faces, exterior, mats["wheel_well"], smooth=False))

        # Flanged rim collar along front, rear & inboard edges of the leg trough (hides cut sawtooth cleanly!)
        tl_v = []
        tl_f = []
        pad_y = 0.042
        pad_x = 0.032
        t_inner = [(t_x0, t_y0_a), (t_x1, t_y1_a), (t_x1, t_y1_b), (t_x0, t_y0_b)]
        t_outer = [
            (t_x0 - sign * pad_x, t_y0_a - pad_y),
            (t_x1, t_y1_a - pad_y),
            (t_x1, t_y1_b + pad_y),
            (t_x0 - sign * pad_x, t_y0_b + pad_y),
        ]
        for (ix, iy), (ox, oy) in zip(t_inner, t_outer):
            zi, _ = _wing_surface_z(bvh, ix, iy)
            zo, _ = _wing_surface_z(bvh, ox, oy)
            tl_v.append((ix, iy, zi - 0.004))
            tl_v.append((ox, oy, zo - 0.004))
        # Front lip (0-1), rear lip (2-3), inboard lip (3-0)
        for ea, eb in ((0, 1), (2, 3), (3, 0)):
            tl_f.append((2 * ea, 2 * eb, 2 * eb + 1, 2 * ea + 1))
        well_parts.append(mesh_object(f"WheelWellTroughRim_{sfx}", tl_v, tl_f, exterior, mats["wheel_well_rib"], smooth=False))

        # 4. Structural chordwise wing ribs inside circular bay roof (3 pressed alloy ribs + flanges)
        for rx_off in (-0.13, 0.0, 0.13):
            rx = cx + sign * rx_off
            half_chord_rib = math.sqrt(max(0.01, (rad - 0.030) ** 2 - rx_off * rx_off))
            zlo_r, zhi_r = _wing_surface_z(bvh, rx, cy)
            z_roof = min(zhi_r - 0.080, zlo_r + 0.150)
            # Rib sits strictly in the upper half of the bay, well ABOVE zlo_r!
            well_parts.append(
                box(
                    f"WellRib_{sfx}_{rx_off:+.2f}",
                    (rx, cy, z_roof - 0.018),
                    (0.012, half_chord_rib * 1.84, 0.032),
                    exterior,
                    mats["wheel_well_rib"],
                )
            )
            well_parts.append(
                box(
                    f"WellRibCap_{sfx}_{rx_off:+.2f}",
                    (rx, cy, z_roof - 0.034),
                    (0.024, half_chord_rib * 1.78, 0.005),
                    exterior,
                    mats["wheel_well_rib"],
                )
            )

        # 5. Hydraulic retract jack (cylinder barrel + chrome piston rod tucked inside trough roof!)
        j_a = (sign * 1.24, 1.61, _wing_surface_z(bvh, sign * 1.24, 1.61)[0] + 0.098)
        j_mid = (sign * 0.94, 1.56, _wing_surface_z(bvh, sign * 0.94, 1.56)[0] + 0.088)
        j_b = (sign * 0.68, 1.52, _wing_surface_z(bvh, sign * 0.68, 1.52)[0] + 0.072)
        well_parts.append(cylinder_between(f"RetractJackBody_{sfx}", j_a, j_mid, 0.019, exterior, mats["wheel_well_rib"], vertices=10))
        well_parts.append(cylinder_between(f"RetractJackRod_{sfx}", j_mid, j_b, 0.010, exterior, mats["chrome"], vertices=10))

        # 6. Twin copper/brass hydraulic lines snaking along aft wall of trough into wheel bay
        for l_idx, (y_off, z_off) in enumerate(((0.0, 0.085), (0.018, 0.105))):
            pts = [
                (sign * 0.68, 1.44 + y_off, _wing_surface_z(bvh, sign * 0.68, 1.44)[0] + z_off),
                (sign * 1.00, 1.49 + y_off, _wing_surface_z(bvh, sign * 1.00, 1.49)[0] + z_off),
                (sign * 1.32, 1.52 + y_off, _wing_surface_z(bvh, sign * 1.32, 1.52)[0] + z_off),
                (sign * 1.54, 1.41 + y_off, _wing_surface_z(bvh, sign * 1.54, 1.41)[0] + z_off + 0.012),
                (sign * 1.72, 1.56 + y_off, _wing_surface_z(bvh, sign * 1.72, 1.56)[0] + z_off + 0.012),
            ]
            well_parts.append(tube_from_points(f"WellHydLine{l_idx}_{sfx}", pts, 0.005, exterior, mats["hydraulic_brass"], resolution=1))

        # 7. Up-lock latch housing inside outer circular bay roof
        well_parts.append(
            box(
                f"WellUplock_{sfx}",
                (cx + sign * 0.16, cy + 0.03, bay_roof_z - 0.020),
                (0.050, 0.060, 0.028),
                exterior,
                mats["dark"],
            )
        )

    return well_parts


def build_detailed_tyre_and_hub(
    suffix: str,
    sign: float,
    pivot: Vector,
    tyre_isls: list[dict],
    squat: float,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[Vector, list[bpy.types.Object], list[bpy.types.Object]]:
    """Build a crisp Dunlop 5-groove treaded Spitfire main tyre + 5-spoke magnesium
    wheel hub, axle cap & inner brake drum in WORLD space matched to MH434's exact
    wheel bounds (preserving exact Z_min = -1.480 m ground contact).

    Returns (wheel_center_world, spinning_wheel_parts, stationary_brake_parts) so the
    tyre + 5-spoke hub can spin cleanly about the axle while the inner brake drum rides
    only the oleo compression axis.
    """
    pts = [p for isl in tyre_isls for p in isl["coords"]]
    cx = 0.5 * (min(p.x for p in pts) + max(p.x for p in pts))
    cy = 0.5 * (min(p.y for p in pts) + max(p.y for p in pts))
    cz = 0.5 * (min(p.z for p in pts) + max(p.z for p in pts)) + squat
    r_outer = 0.5 * (max(p.z for p in pts) - min(p.z for p in pts))  # ~0.3135 m
    half_w = 0.5 * (max(p.x for p in pts) - min(p.x for p in pts))   # ~0.095 m
    r_rim = r_outer * 0.545

    # Build directly in WORLD space (join_meshes converts into GearDoor's pivot local space!)
    center = Vector((cx, cy, cz))
    tread_g = 0.0065
    prof = [
        (-half_w * 0.72, r_rim, False),
        (-half_w * 0.88, r_rim + 0.014, False),
        (-half_w * 0.99, r_rim + 0.058, False),
        (-half_w * 0.96, r_outer - 0.042, False),
        (-half_w * 0.78, r_outer - 0.012, True),
        (-half_w * 0.62, r_outer - 0.003, True),
        (-half_w * 0.56, r_outer - tread_g, True),
        (-half_w * 0.50, r_outer - 0.002, True),
        (-half_w * 0.34, r_outer - 0.001, True),
        (-half_w * 0.28, r_outer - tread_g, True),
        (-half_w * 0.22, r_outer, True),
        (-half_w * 0.06, r_outer, True),
        (0.0, r_outer - tread_g, True),
        (half_w * 0.06, r_outer, True),
        (half_w * 0.22, r_outer, True),
        (half_w * 0.28, r_outer - tread_g, True),
        (half_w * 0.34, r_outer - 0.001, True),
        (half_w * 0.50, r_outer - 0.002, True),
        (half_w * 0.56, r_outer - tread_g, True),
        (half_w * 0.62, r_outer - 0.003, True),
        (half_w * 0.78, r_outer - 0.012, True),
        (half_w * 0.96, r_outer - 0.042, False),
        (half_w * 0.99, r_rim + 0.058, False),
        (half_w * 0.88, r_rim + 0.014, False),
        (half_w * 0.72, r_rim, False),
    ]
    n_rad = 32
    n_p = len(prof)
    verts = []
    for i in range(n_rad):
        ang = math.tau * i / n_rad
        ca, sa = math.cos(ang), math.sin(ang)
        for xo, r, _ in prof:
            verts.append((center.x + xo, center.y + r * ca, center.z + r * sa))
    faces = []
    tread_flags = []
    for i in range(n_rad):
        ni = (i + 1) % n_rad
        for j in range(n_p - 1):
            a = i * n_p + j
            b = i * n_p + j + 1
            c = ni * n_p + j + 1
            d = ni * n_p + j
            faces.append((a, b, c, d))
            tread_flags.append(prof[j][2] and prof[j + 1][2])
    tyre_obj = mesh_object(f"GearTyreDetailed_{suffix}", verts, faces, exterior, mats["tyre"], smooth=True)
    tyre_obj.data.materials.append(mats["tyre_tread"])
    for poly, is_tr in zip(tyre_obj.data.polygons, tread_flags):
        if is_tr:
            poly.material_index = 1

    parts: list[bpy.types.Object] = [tyre_obj]

    # Spitfire Mk IX 5-spoke magnesium wheel hub:
    # Inner barrel + recessed dark backplate + proud 5 cast spokes + central axle cap nut!
    out_x = center.x + sign * (half_w * 0.62)
    parts.append(
        cylinder(
            f"GearRim_{suffix}",
            (center.x - sign * (half_w * 0.08), center.y, center.z),
            r_rim + 0.005,
            half_w * 1.24,
            exterior,
            mats["metal_hub"],
            axis=(1.0, 0.0, 0.0),
            vertices=24,
        )
    )
    # Dark recessed hub dish facing OUTBOARD so the 5 cast spokes stand out in relief
    parts.append(
        cylinder(
            f"GearHubRecess_{suffix}",
            (out_x - sign * 0.018, center.y, center.z),
            r_rim * 0.84,
            0.016,
            exterior,
            mats["dark"],
            axis=(1.0, 0.0, 0.0),
            vertices=20,
        )
    )
    # Outer rim bead ring (keeps hub crisp around spokes)
    rim_ring_pts = [
        (out_x - sign * 0.004, center.y + (r_rim * 0.90) * math.cos(math.tau * k / 20), center.z + (r_rim * 0.90) * math.sin(math.tau * k / 20))
        for k in range(21)
    ]
    parts.append(tube_from_points(f"GearRimBead_{suffix}", rim_ring_pts, 0.014, exterior, mats["metal_hub"], resolution=1))
    # Central axle boss & hex cap nut standing proud of the dish
    parts.append(
        cylinder(
            f"GearAxleCap_{suffix}",
            (out_x + sign * 0.004, center.y, center.z),
            0.044,
            0.036,
            exterior,
            mats["metal_strut"],
            axis=(1.0, 0.0, 0.0),
            vertices=12,
        )
    )
    # 5 radial cast-magnesium wheel spokes proud of the dark recessed dish
    for k in range(5):
        ang = math.tau * k / 5.0
        sa_v = Vector((out_x + sign * 0.002, center.y + 0.036 * math.cos(ang), center.z + 0.036 * math.sin(ang)))
        sb_v = Vector((out_x - sign * 0.004, center.y + (r_rim * 0.88) * math.cos(ang), center.z + (r_rim * 0.88) * math.sin(ang)))
        parts.append(cylinder_between(f"GearSpoke{k}_{suffix}", sa_v, sb_v, 0.016, exterior, mats["metal_hub"], vertices=8))
    # Inner hydraulic brake drum housing (faces inboard toward oleo fork; does not spin)
    in_x = center.x - sign * (half_w * 0.68)
    brake_parts: list[bpy.types.Object] = [
        cylinder(
            f"GearBrakeDrum_{suffix}",
            (in_x, center.y, center.z),
            r_rim * 0.72,
            0.044,
            exterior,
            mats["dark"],
            axis=(1.0, 0.0, 0.0),
            vertices=18,
        )
    ]
    return center, parts, brake_parts


def build_oleo_hardware(
    suffix: str,
    sign: float,
    pivot: Vector,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[list[bpy.types.Object], list[bpy.types.Object]]:
    """Build gleaming chrome oleo lower piston sleeve, rubber dust-wiper seal,
    articulated torque links (scissor), flexible brake hose with P-clamps, and
    gear-door standoff brackets directly in WORLD space.

    Returns (upper_leg_parts, lower_sliding_oleo_parts) so the lower chrome oleo piston
    and axle assembly compress smoothly along the strut axis from live gear loads.
    """
    upper_parts: list[bpy.types.Object] = []
    lower_parts: list[bpy.types.Object] = []

    p_top = Vector((sign * 0.612, 1.485, -0.360))
    p_bot = Vector((sign * 0.732, 1.800, -1.160))
    axis = (p_bot - p_top).normalized()
    length = (p_bot - p_top).length

    def along(t: float) -> Vector:
        return p_top + axis * (t * length)

    aft = Vector((0.0, -1.0, 0.0))
    aft = (aft - axis * aft.dot(axis)).normalized()
    out_dir = Vector((sign, 0.0, 0.0))
    out_dir = (out_dir - axis * out_dir.dot(axis)).normalized()

    # 1. Chrome oleo lower sliding piston (t = 0.56..0.95, extra upper lap so droop never
    # reveals a gap beneath the gland collar) + rubber dust-wiper gland collar on upper leg.
    lower_parts.append(cylinder_between(f"OleoChromePiston_{suffix}", along(0.56), along(0.95), 0.032, exterior, mats["chrome"], vertices=16))
    upper_parts.append(cylinder_between(f"OleoGlandSeal_{suffix}", along(0.63), along(0.68), 0.043, exterior, mats["dark"], vertices=16))

    # 2. Articulated torque links / scissor assembly on aft face of oleo!
    lug_hi = along(0.60) + aft * 0.036
    knuckle = along(0.76) + aft * 0.125
    lug_lo = along(0.91) + aft * 0.034
    for side_off in (-0.016, 0.016):
        off_v = out_dir * side_off
        upper_parts.append(cylinder_between(f"ScissorUpper_{suffix}_{side_off:+.2f}", lug_hi + off_v, knuckle + off_v, 0.009, exterior, mats["metal_strut"], vertices=8))
        lower_parts.append(cylinder_between(f"ScissorLower_{suffix}_{side_off:+.2f}", knuckle + off_v, lug_lo + off_v, 0.009, exterior, mats["metal_strut"], vertices=8))
    for name_k, pt_k, target_list in (
        ("ScissorLugHi", lug_hi, upper_parts),
        ("ScissorKnuckle", knuckle, upper_parts),
        ("ScissorLugLo", lug_lo, lower_parts),
    ):
        target_list.append(
            cylinder_between(
                f"{name_k}_{suffix}",
                pt_k - out_dir * 0.025,
                pt_k + out_dir * 0.025,
                0.0115,
                exterior,
                mats["dark"],
                vertices=10,
            )
        )

    # 3. Flexible hydraulic brake hose looping down aft-inboard leg around scissor into inner brake drum
    in_dir = -out_dir
    brake_pts = [
        along(0.06) + aft * 0.040 + in_dir * 0.018,
        along(0.32) + aft * 0.044 + in_dir * 0.022,
        along(0.58) + aft * 0.048 + in_dir * 0.024,
        along(0.73) + aft * 0.098 + in_dir * 0.030,
        along(0.86) + aft * 0.082 + in_dir * 0.022,
        along(0.95) + aft * 0.035 + out_dir * 0.035,
        Vector((sign * 0.805, 1.795, -1.165)),
    ]
    upper_parts.append(tube_from_points(f"BrakeHose_{suffix}", brake_pts, 0.0068, exterior, mats["dark"], resolution=1))
    for tc in (0.32, 0.58):
        pc = along(tc) + aft * 0.044 + in_dir * 0.014
        upper_parts.append(cylinder_between(f"BrakeClamp_{suffix}_{tc:.2f}", pc - out_dir * 0.014, pc + out_dir * 0.014, 0.012, exterior, mats["metal_strut"], vertices=8))
    lower_parts.append(cylinder_between(f"BrakeUnion_{suffix}", brake_pts[-2], brake_pts[-1], 0.0095, exterior, mats["hydraulic_brass"], vertices=8))

    # 4. Two crisp aluminum standoff brackets tying the gear fairing door to the upper leg
    for td in (0.24, 0.56):
        pa = along(td)
        pb = pa + out_dir * 0.055 + Vector((0.0, -0.015, 0.0))
        upper_parts.append(cylinder_between(f"DoorBracket_{suffix}_{td:.2f}", pa, pb, 0.009, exterior, mats["metal_strut"], vertices=8))

    return upper_parts, lower_parts


def main() -> None:
    fast = os.environ.get("AIRCRAFT_FAST", "0") == "1"
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    mh434_glb = os.path.join(
        root,
        "art",
        "reference-models",
        "spitfire-mk9-mh434-mgg8",
        "source",
        "supermarine-spitfire.glb",
    )
    model_dir = os.path.join(root, "game", "assets", "aircraft", "spitfire-mk9", "model")
    source_dir = os.path.join(root, "art", "aircraft", "spitfire-mk9")
    texture_dir = os.path.join(model_dir, "textures")
    os.makedirs(texture_dir, exist_ok=True)
    os.makedirs(source_dir, exist_ok=True)

    # 1. Import MH434 CC0 source mesh into a fresh scene.
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=mh434_glb)

    # Compute exact levelling + Iron Skies frame transform.
    pitch_rad = math.radians(MH434_PITCH_DEG)
    m_rot = Matrix.Rotation(-pitch_rad, 4, "X") @ Matrix.Rotation(math.pi, 4, "Z")
    bfp_src = bpy.data.objects["blind_flying_panel"]
    sp_tip = max((m_rot @ bfp_src.matrix_world @ v.co for v in bfp_src.data.vertices), key=lambda p: p.y)
    shift = Vector((0.0, NOSE_Y - sp_tip.y, THRUST_Z - sp_tip.z))
    m_xform = Matrix.Translation(shift) @ m_rot

    for obj in list(bpy.context.scene.objects):
        if obj.type == "MESH":
            obj.data.transform(m_xform @ obj.matrix_world)
            obj.matrix_world = Matrix.Identity(4)

    # Extract topological islands before resetting scene.
    am_islands = extract_islands(bpy.data.objects["aerial_mast"])
    bfp_islands = extract_islands(bpy.data.objects["blind_flying_panel"])
    carb_islands = extract_islands(bpy.data.objects["carb_intake"])
    glass_islands = extract_islands(bpy.data.objects["gunsight_glass"])
    nav_green_isl = extract_islands(bpy.data.objects["nav_green"])
    nav_red_isl = extract_islands(bpy.data.objects["nav_red"])
    nav_tail_isl = extract_islands(bpy.data.objects["nav_tail"])

    am_grp = classify_aerial_mast(am_islands)
    bfp_grp = classify_bfp(bfp_islands)

    print(
        f"[spitfire] MH434 islands classified: aerial_mast={len(am_islands)} "
        f"(dropped decals={len(bfp_grp['drop_decals'])} islands, "
        f"{sum(i['n_faces'] for i in bfp_grp['drop_decals'])} faces)"
    )

    # 2. Rebuild cleanly into Iron Skies collections and contract nodes.
    reset_scene()
    exterior = new_collection("EXTERIOR")
    cockpit = new_collection("COCKPIT")
    mats = create_materials(texture_dir)

    # --- Fuselage (decimate intact hull first, then bisect seamlessly) ---
    fuse_raw = make_mesh_from_islands(
        "FuselageIntact",
        am_grp["fuselage"],
        exterior,
        mats["airframe"],
        decimate_ratio=0.23,
        split_angle_deg=180.0,  # smooth fuselage skin
    )
    fuselage_front, fuselage_center, fuselage_rear = slice_fuselage(
        fuse_raw, FUSELAGE_CUT_FRONT_Y, FUSELAGE_CUT_REAR_Y, exterior, mats["airframe"]
    )
    # Attach port cockpit door detail into FuselageCenter so it hides in cockpit view.
    if am_grp["cockpit_door"]:
        door_obj = make_mesh_from_islands(
            "CockpitDoorPanel",
            am_grp["cockpit_door"],
            exterior,
            mats["airframe"],
            decimate_ratio=1.0,
            split_angle_deg=45.0,
        )
        fuselage_center = join_meshes("FuselageCenter", [fuselage_center, door_obj], exterior)

    # --- Control surfaces with exact 3D leading-edge / rudder-post hinge pivots ---
    def fit_leading_edge_pivot(pts: list[Vector]) -> Vector:
        xs = [p.x for p in pts]
        x0, x1 = min(xs), max(xs)
        endpoints: list[Vector] = []
        for frac in (0.10, 0.90):
            xt = x0 + frac * (x1 - x0)
            band = [p for p in pts if abs(p.x - xt) < 0.08]
            if not band:
                band = sorted(pts, key=lambda p: abs(p.x - xt))[:16]
            max_y = max(p.y for p in band)
            le = [p for p in band if p.y > max_y - 0.015]
            endpoints.append(Vector((
                sum(p.x for p in le) / len(le),
                sum(p.y for p in le) / len(le),
                sum(p.z for p in le) / len(le),
            )))
        return 0.5 * (endpoints[0] + endpoints[1])

    def build_hinged_surface(name: str, isls: list[dict], decimate: float, hinge_mode: str):
        all_pts = [p for isl in isls for p in isl["coords"]]
        lo = Vector((min(p.x for p in all_pts), min(p.y for p in all_pts), min(p.z for p in all_pts)))
        hi = Vector((max(p.x for p in all_pts), max(p.y for p in all_pts), max(p.z for p in all_pts)))
        if hinge_mode in ("wing_le", "tail_le"):
            pivot = fit_leading_edge_pivot(all_pts)
        elif hinge_mode == "rudder":
            # True vertical rudder hinge post (aligned with fin aft shroud Y = -4.591,
            # ignoring the forward-projecting aerodynamic horn balance above Z = 1.49 m).
            pivot = Vector((0.0, -4.585, 0.750))
        else:
            pivot = (lo + hi) * 0.5
        return make_mesh_from_islands(
            name, isls, exterior, mats["airframe"], pivot=pivot, decimate_ratio=decimate, split_angle_deg=26.0
        )

    def build_split_flap(
        suffix: str,
        sign: float,
        isls: list[dict],
        decimate: float,
    ) -> tuple[bpy.types.Object, bpy.types.Object, list[bpy.types.Object]]:
        return build_mh434_split_flap(
            suffix, sign, isls, decimate, exterior, mats, fit_leading_edge_pivot
        )

    # Reshape MH434's slightly over-tall/full vertical Fin + Rudder to the measured standard
    # rounded Spitfire LF Mk IX profile (IWM E(MOS) 1323 MJ502, CH 5291, CC0 Mk Vb: crown
    # +1.595 m, fin LE -3.995..-4.310), preserving the exact vertical rudder hinge at Y = -4.591,
    # untouched aft rudder TE at Y <= -4.86, and continuous fin-tip transition (<= 2.5 mm).
    def _smoothstep(e0: float, e1: float, x: float) -> float:
        t = max(0.0, min(1.0, (x - e0) / max(e1 - e0, 1e-6)))
        return t * t * (3.0 - 2.0 * t)

    def _warp_mk9_tail_islands(isls: list[dict]) -> list[dict]:
        y_h = -4.591
        z0 = 0.68
        out = []
        for isl in isls:
            new_coords = []
            for p in isl["coords"]:
                y, z = p.y, p.z
                if z > z0:
                    wz = _smoothstep(z0, 0.88, z)
                    wy_z = 1.0 - _smoothstep(4.58, 4.86, -y)
                    t_z = max(0.0, (z - z0) / (1.665 - z0))
                    z_new = z - 0.068 * (t_z ** 0.95) * wz * wy_z
                    if y > y_h:
                        frac_y = (
                            0.145 * (1.0 - 0.55 * _smoothstep(0.82, 1.15, z))
                            + 0.055 * _smoothstep(1.20, 1.50, z)
                        ) * wz
                        y_new = y_h + (y - y_h) * (1.0 - frac_y)
                    else:
                        y_new = y
                    new_coords.append(Vector((p.x, y_new, z_new)))
                else:
                    new_coords.append(p.copy())
            lo = Vector((min(q.x for q in new_coords), min(q.y for q in new_coords), min(q.z for q in new_coords)))
            hi = Vector((max(q.x for q in new_coords), max(q.y for q in new_coords), max(q.z for q in new_coords)))
            d = dict(isl)
            d["coords"] = new_coords
            d["min"] = lo
            d["max"] = hi
            d["size"] = hi - lo
            d["ctr"] = (lo + hi) * 0.5
            out.append(d)
        return out

    fin_isls_warped = _warp_mk9_tail_islands(am_grp["fin"])
    rudder_isls_warped = _warp_mk9_tail_islands(am_grp["rudder"])

    _, flap_upper_l, flap_bay_l = build_split_flap("L", -1.0, am_grp["flap_l"], 0.14)
    _, flap_upper_r, flap_bay_r = build_split_flap("R", 1.0, am_grp["flap_r"], 0.14)
    build_hinged_surface("ElevatorL", am_grp["elevator_l"], 0.14, "tail_le")
    build_hinged_surface("ElevatorR", am_grp["elevator_r"], 0.14, "tail_le")
    build_hinged_surface("Rudder", rudder_isls_warped, 0.20, "rudder")

    # Twin underwing radiator exit flaps (automatic thermostatic shutters, hinged at forward edge)
    for side, suffix in (("l", "L"), ("r", "R")):
        r_isls = am_grp[f"rad_flap_{side}"]
        if r_isls:
            r_pts = [p for isl in r_isls for p in isl["coords"]]
            max_y = max(p.y for p in r_pts)
            le = [p for p in r_pts if p.y > max_y - 0.01]
            r_pivot = Vector((
                0.5 * (min(p.x for p in r_pts) + max(p.x for p in r_pts)),
                sum(p.y for p in le) / len(le),
                sum(p.z for p in le) / len(le),
            ))
            make_mesh_from_islands(
                f"RadiatorFlap{suffix}", r_isls, exterior, mats["airframe"],
                pivot=r_pivot, decimate_ratio=1.0, split_angle_deg=35.0,
            )

    # --- Static painted airframe (joined into ExteriorStatic, slot 0 = airframe) ---
    wing_obj = make_mesh_from_islands("Wing", am_grp["wings"], exterior, mats["airframe"], decimate_ratio=0.148, split_angle_deg=28.0)
    well_hw_parts = carve_and_build_wheel_wells(wing_obj, mats, exterior)
    aileron_coves, _ = rebuild_mh434_ailerons(
        wing_obj, am_grp["wings"], am_grp["aileron_l"], am_grp["aileron_r"], exterior, mats["airframe"]
    )
    static_painted = [
        wing_obj,
        *aileron_coves,
        flap_upper_l,
        flap_upper_r,
        make_mesh_from_islands("Tailplane", am_grp["tailplane"], exterior, mats["airframe"], decimate_ratio=0.11, split_angle_deg=28.0),
        make_mesh_from_islands("Fin", fin_isls_warped, exterior, mats["airframe"], decimate_ratio=0.22, split_angle_deg=32.0),
        make_mesh_from_islands("WingFillets", am_grp["fillets"], exterior, mats["airframe"], decimate_ratio=0.40, split_angle_deg=45.0),
        make_mesh_from_islands("PaintedDetails", am_grp["details_painted"], exterior, mats["airframe"], decimate_ratio=0.65, split_angle_deg=38.0),
        make_mesh_from_islands("SpinnerCone", bfp_grp["spinner_cone"], exterior, mats["airframe"], decimate_ratio=0.60, split_angle_deg=45.0),
    ]
    exterior_static = join_meshes("ExteriorStatic", static_painted, exterior)

    # --- Static unpainted exterior hardware (separate mesh so LOD1/2 keeps clean materials) ---
    hardware_parts = list(well_hw_parts) + flap_bay_l + flap_bay_r
    # Dark interior radiator exit core baffles so opening the radiator flaps reveals a dark duct
    for sign, suffix in ((-1.0, "L"), (1.0, "R")):
        hardware_parts.append(
            box(f"RadExitBaffle_{suffix}", (sign * 1.10, 0.085, -0.375), (0.39, 0.018, 0.28), exterior, mats["rad_core"])
        )
    if bfp_grp["spinner_back"]:
        hardware_parts.append(make_mesh_from_islands("SpinnerBack", bfp_grp["spinner_back"], exterior, mats["dark"], split_angle_deg=42.0))
    if bfp_grp["exhaust_pipes"]:
        hardware_parts.append(make_mesh_from_islands("Exhausts", bfp_grp["exhaust_pipes"], exterior, mats["hot_steel"], split_angle_deg=42.0))
    if bfp_grp["exhaust_bores"]:
        hardware_parts.append(make_mesh_from_islands("ExhaustBores", bfp_grp["exhaust_bores"], exterior, mats["exhaust_bore"], split_angle_deg=60.0))
    if bfp_grp["gun_barrels"]:
        hardware_parts.append(make_mesh_from_islands("CannonBarrels", bfp_grp["gun_barrels"], exterior, mats["gun_metal"], split_angle_deg=42.0))
    if bfp_grp["gun_ports"]:
        hardware_parts.append(make_mesh_from_islands("GunPorts", bfp_grp["gun_ports"], exterior, mats["exhaust_bore"], split_angle_deg=60.0))
    if am_grp["aerial_mast"]:
        hardware_parts.append(make_mesh_from_islands("AerialMast", am_grp["aerial_mast"], exterior, mats["dark"], split_angle_deg=38.0))
    if bfp_grp["pitot_and_aerial"]:
        hardware_parts.append(make_mesh_from_islands("PitotAerial", bfp_grp["pitot_and_aerial"], exterior, mats["gun_metal"], split_angle_deg=42.0))
    if carb_islands or bfp_grp["radiator_matrices"]:
        hardware_parts.append(make_mesh_from_islands("RadiatorGrilles", carb_islands + bfp_grp["radiator_matrices"], exterior, mats["rad_core"], split_angle_deg=45.0))
    if bfp_grp["aft_quarter_glass"]:
        hardware_parts.append(make_mesh_from_islands("AftQuarterGlass", bfp_grp["aft_quarter_glass"], exterior, mats["aft_glass"], split_angle_deg=45.0))
    if nav_green_isl:
        hardware_parts.append(make_mesh_from_islands("NavGreen", nav_green_isl, exterior, mats["starboard_lens"], split_angle_deg=60.0))
    if nav_red_isl:
        hardware_parts.append(make_mesh_from_islands("NavRed", nav_red_isl, exterior, mats["port_lens"], split_angle_deg=60.0))
    if nav_tail_isl:
        hardware_parts.append(make_mesh_from_islands("NavTail", nav_tail_isl, exterior, mats["tail_lens"], split_angle_deg=60.0))
    if hardware_parts:
        join_meshes("ExteriorHardware", hardware_parts, exterior)

    # --- Propeller (EMPTY at thrust axis, 4 individual PropBlade0..3 for visual pitch twist) ---
    blade_pts = [p for isl in bfp_grp["prop_blades"] for p in isl["coords"]]
    prop_y = sum(p.y for p in blade_pts) / len(blade_pts)
    prop_pivot = Vector((0.0, prop_y, THRUST_Z))
    prop_empty = empty("Propeller", prop_pivot, exterior)
    # Sort the 4 Rotol blade islands into cardinal quadrants (+X=0, +Z/up=1, -X=2, -Z/down=3)
    # matching Godot (+X, +Y, -X, -Y) radial pitch axes.
    quad_bins: list[list[dict]] = [[], [], [], []]
    for isl in bfp_grp["prop_blades"]:
        ang = math.atan2(isl["ctr"].z - THRUST_Z, isl["ctr"].x) % math.tau
        q_idx = int((ang + math.pi * 0.25) / (math.pi * 0.5)) % 4
        quad_bins[q_idx].append(isl)
    for b_idx, bin_isls in enumerate(quad_bins):
        if not bin_isls:
            continue
        blade_obj = make_mesh_from_islands(
            f"PropBlade{b_idx}",
            bin_isls,
            exterior,
            mats["prop_blade"],
            pivot=prop_pivot,
            decimate_ratio=0.20,
            split_angle_deg=180.0,
        )
        # Strip internal r~=1.53 m cross-section bulkhead cap faces between blade body & yellow tip
        # (eliminates 3-face non-manifold T-junctions & 31-34 inconsistent-winding tip edges per blade!),
        # then re-normalize outward winding AFTER decimation.
        bm_pb = bmesh.new()
        bm_pb.from_mesh(blade_obj.data)
        bmesh.ops.remove_doubles(bm_pb, verts=bm_pb.verts, dist=0.0005)
        bmesh.ops.dissolve_degenerate(bm_pb, dist=0.0002, edges=bm_pb.edges[:])
        bulk_faces = []
        for cf in bm_pb.faces:
            rs = [math.hypot(v.co.x, v.co.z) for v in cf.verts]
            r_avg = sum(rs) / len(rs)
            if 1.49 < r_avg < 1.56 and (max(rs) - min(rs)) < 0.012:
                bulk_faces.append(cf)
        if bulk_faces:
            bmesh.ops.delete(bm_pb, geom=bulk_faces, context="FACES")
        bmesh.ops.recalc_face_normals(bm_pb, faces=bm_pb.faces)
        # Verify outward signed volume relative to blade centroid
        ctr_pb = sum((v.co for v in bm_pb.verts), Vector((0.0, 0.0, 0.0))) / max(1, len(bm_pb.verts))
        vol_pb = 0.0
        for cf in bm_pb.faces:
            vs = [v.co - ctr_pb for v in cf.verts]
            for k in range(1, len(vs) - 1):
                vol_pb += vs[0].dot(vs[k].cross(vs[k + 1])) / 6.0
        if vol_pb < 0.0:
            bmesh.ops.reverse_faces(bm_pb, faces=bm_pb.faces)
        bm_pb.to_mesh(blade_obj.data)
        bm_pb.free()
        blade_obj.data.update()
        bpy.ops.object.select_all(action="DESELECT")
        blade_obj.select_set(True)
        bpy.context.view_layer.objects.active = blade_obj
        es_pb = blade_obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        es_pb.use_edge_angle = True
        es_pb.split_angle = math.radians(38.0)
        es_pb.use_edge_sharp = False
        bpy.ops.object.modifier_apply(modifier=es_pb.name)
        # Assign yellow warning tips to outer ~11 cm of each Rotol blade (r > 1.525 m).
        blade_obj.data.materials.append(mats["tip_yellow"])
        for poly in blade_obj.data.polygons:
            if math.hypot(poly.center.x, poly.center.z) > 1.525:
                poly.material_index = 1
        parent_keep(blade_obj, prop_empty)

    # --- Fixed windscreen glazing (Canopy) + Sliding hood (CanopyHood) + Fixed frames/tub (CanopyFrameLegacy) ---
    # Split MH434's outer glazing cleanly into fixed windscreen + armoured glass (Canopy) and
    # bulged sliding hood (CanopyHoodGlass + CanopyHoodFrame under CanopyHood) so the hood slides
    # aft along the external fuselage rails while the windscreen & mirror stay fixed.
    windscreen_glass = [
        isl for isl in glass_islands
        if (isl["n_faces"] > 50 and isl["ctr"].y > 0.295)
        or (isl["n_faces"] <= 50 and isl["max"].z > 0.85 and isl["ctr"].y > 0.35)
    ]
    sliding_hood_glass = [
        isl for isl in glass_islands
        if isl["n_faces"] > 50 and isl["ctr"].y <= 0.295
    ]
    inner_sight_glass = [
        isl for isl in glass_islands
        if isl not in windscreen_glass and isl not in sliding_hood_glass
    ]
    make_mesh_from_islands("Canopy", windscreen_glass, exterior, mats["glass"], decimate_ratio=1.0, split_angle_deg=45.0)

    canopy_hood_empty = empty("CanopyHood", (0.0, 0.0, 0.0), exterior)
    if sliding_hood_glass:
        hood_glass_obj = make_mesh_from_islands(
            "CanopyHoodGlass", sliding_hood_glass, exterior, mats["glass"], decimate_ratio=1.0, split_angle_deg=45.0
        )
        parent_keep(hood_glass_obj, canopy_hood_empty)
    if am_grp["hood_frames"]:
        hood_frame_obj = make_mesh_from_islands(
            "CanopyHoodFrame", am_grp["hood_frames"], exterior, mats["airframe"], split_angle_deg=42.0
        )
        parent_keep(hood_frame_obj, canopy_hood_empty)

    legacy_frame_parts = []
    if am_grp["canopy_frames"]:
        legacy_frame_parts.append(
            make_mesh_from_islands("CanopyFramesPainted", am_grp["canopy_frames"], exterior, mats["airframe"], split_angle_deg=42.0)
        )
    if bfp_grp["mirror_glass"]:
        legacy_frame_parts.append(make_mesh_from_islands("MirrorFace", bfp_grp["mirror_glass"], exterior, mats["chrome"], split_angle_deg=45.0))
    if inner_sight_glass:
        legacy_frame_parts.append(make_mesh_from_islands("ExtSightGlass", inner_sight_glass, exterior, mats["glass"], split_angle_deg=45.0))
    if bfp_grp["cockpit_interior_ext"]:
        legacy_frame_parts.append(make_mesh_from_islands("ExtCockpitTub", bfp_grp["cockpit_interior_ext"], exterior, mats["interior"], decimate_ratio=0.55, split_angle_deg=45.0))
    if bfp_grp["cockpit_leather"]:
        legacy_frame_parts.append(make_mesh_from_islands("ExtCockpitSeat", bfp_grp["cockpit_leather"], exterior, mats["leather"], split_angle_deg=45.0))
    if bfp_grp["cockpit_dark"]:
        legacy_frame_parts.append(make_mesh_from_islands("ExtCockpitDark", bfp_grp["cockpit_dark"], exterior, mats["cockpit_dark"], split_angle_deg=45.0))
    if bfp_grp["cockpit_dials"]:
        legacy_frame_parts.append(make_mesh_from_islands("ExtCockpitDials", bfp_grp["cockpit_dials"], exterior, mats["gauge_face"], split_angle_deg=45.0))
    if legacy_frame_parts:
        join_meshes("CanopyFrameLegacy", legacy_frame_parts, exterior)

    # --- Landing gear: GearMainL, GearMainR (articulated oleo + spinning wheel), GearTail ---
    for side, suffix, sign in (("l", "L", -1.0), ("r", "R", 1.0)):
        strut_isls = bfp_grp[f"gear_main_{side}_strut"]
        strut_pts = [p for isl in strut_isls for p in isl["coords"]]
        top_z = max(p.z for p in strut_pts)
        top_pts = [p for p in strut_pts if p.z > top_z - 0.12]
        pivot = Vector((
            sum(p.x for p in top_pts) / len(top_pts),
            sum(p.y for p in top_pts) / len(top_pts),
            top_z,
        ))
        gear_empty = empty(f"GearMain{suffix}", pivot, exterior)

        # Apply static oleo squat to the lower wheel/hub/axle assembly so wheels sit cleanly
        # on the tarmac at static equilibrium while allowing dynamic oleo compression & spin.
        squat = MAIN_GEAR_STATIC_SQUAT_M
        upper_parts = []
        # Painted main gear fairing door (slot 0 = airframe for LOD/material consistency)
        if am_grp[f"gear_door_{side}"]:
            upper_parts.append(make_mesh_from_islands(
                f"GearDoor{suffix}", am_grp[f"gear_door_{side}"], exterior, mats["airframe"], pivot=pivot, split_angle_deg=42.0
            ))
        # Upper strut cylinder (tuck lower end cleanly inside the rubber oleo gland seal so
        # the separate sliding chrome oleo piston + axle can compress without ghost geometry)
        strut_obj = make_mesh_from_islands(
            f"GearStrut{suffix}", strut_isls, exterior, mats["metal_strut"],
            pivot=pivot, decimate_ratio=1.0, split_angle_deg=42.0,
        )
        for v in strut_obj.data.vertices:
            if v.co.z < -0.56:
                v.co.z = -0.56
        strut_obj.data.update()
        upper_parts.append(strut_obj)

        # High-detail Dunlop 5-groove treaded tyre + 5-spoke magnesium wheel hub & inner brake drum
        wheel_center, wheel_spin_parts, brake_parts = build_detailed_tyre_and_hub(
            suffix, sign, pivot, bfp_grp[f"gear_main_{side}_tyre"], squat, mats, exterior
        )
        # Chrome oleo piston, torque links (scissor), flexible brake hose, clamps & door brackets
        oleo_upper, oleo_lower = build_oleo_hardware(suffix, sign, pivot, mats, exterior)
        upper_parts.extend(oleo_upper)

        assembly = join_meshes(f"GearAssembly{suffix}", upper_parts, exterior)
        parent_keep(assembly, gear_empty)

        # Articulated lower oleo node (translates along Vickers strut axis from live gear load)
        oleo_empty = empty(f"GearOleo{suffix}", wheel_center, exterior)
        parent_keep(oleo_empty, gear_empty)

        oleo_piston = join_meshes(f"GearOleoPiston{suffix}", oleo_lower + brake_parts, exterior)
        bpy.context.view_layer.update()
        oleo_piston.data.transform(Matrix.Translation(-wheel_center) @ oleo_piston.matrix_world)
        oleo_piston.matrix_world = Matrix.Translation(wheel_center)
        parent_keep(oleo_piston, oleo_empty)

        # Articulated spinning wheel hub + Dunlop tyre node (rotates about local +X axle)
        wheel_empty = empty(f"GearWheel{suffix}", wheel_center, exterior)
        parent_keep(wheel_empty, oleo_empty)

        wheel_mesh = join_meshes(f"GearTyreHub{suffix}", wheel_spin_parts, exterior)
        bpy.context.view_layer.update()
        wheel_mesh.data.transform(Matrix.Translation(-wheel_center) @ wheel_mesh.matrix_world)
        wheel_mesh.matrix_world = Matrix.Translation(wheel_center)
        parent_keep(wheel_mesh, wheel_empty)

    # Tail gear (fixed strut + spinning tailwheel hub & tyre)
    tail_strut_pts = [p for isl in bfp_grp["gear_tail_strut"] for p in isl["coords"]]
    tail_pivot = Vector((0.0, sum(p.y for p in tail_strut_pts) / len(tail_strut_pts), max(p.z for p in tail_strut_pts)))
    tail_empty = empty("GearTail", tail_pivot, exterior)
    tsquat = TAIL_GEAR_STATIC_SQUAT_M
    tail_tyre_pts = [p for isl in bfp_grp["gear_tail_tyre"] for p in isl["coords"]]
    tail_wheel_center = Vector((
        0.5 * (min(p.x for p in tail_tyre_pts) + max(p.x for p in tail_tyre_pts)),
        0.5 * (min(p.y for p in tail_tyre_pts) + max(p.y for p in tail_tyre_pts)),
        0.5 * (min(p.z for p in tail_tyre_pts) + max(p.z for p in tail_tyre_pts)) + tsquat,
    ))
    tail_strut_mesh = make_mesh_from_islands(
        "GearAssemblyTail", bfp_grp["gear_tail_strut"], exterior, mats["metal_strut"],
        pivot=tail_pivot, decimate_ratio=1.0, split_angle_deg=42.0, z_shift=tsquat * 0.5,
    )
    parent_keep(tail_strut_mesh, tail_empty)

    tail_wheel_empty = empty("GearWheelTail", tail_wheel_center, exterior)
    parent_keep(tail_wheel_empty, tail_empty)
    tail_wheel_parts = [
        make_mesh_from_islands("GearTailTyre", bfp_grp["gear_tail_tyre"], exterior, mats["tyre"], pivot=tail_wheel_center, decimate_ratio=0.25, split_angle_deg=45.0, z_shift=tsquat),
        make_mesh_from_islands("GearTailHub", bfp_grp["gear_tail_hub"], exterior, mats["metal_hub"], pivot=tail_wheel_center, decimate_ratio=0.60, split_angle_deg=42.0, z_shift=tsquat),
    ]
    tail_wheel_mesh = join_meshes("GearTyreHubTail", tail_wheel_parts, exterior)
    parent_keep(tail_wheel_mesh, tail_wheel_empty)

    # --- Legacy fallback cockpit + DamageSmokeAnchor ---
    build_legacy_cockpit_fallback(cockpit, mats)
    empty("DamageSmokeAnchor", (0.0, 2.55, THRUST_Z + 0.05), exterior)

    # 3. Shared 4K UV atlas for every airframe-painted mesh + standard UVs for hardware.
    painted = textured_objects(collection_objects(exterior), "airframe")
    atlas_unwrap(painted, margin=0.0022)
    others = [
        obj for obj in collection_objects(exterior) + collection_objects(cockpit)
        if obj.type == "MESH" and obj not in painted
    ]
    uv_unwrap_all(others)

    # 4. Bake 2K world-space AO + 4K geometry buffers, then synthesize 4K photoreal PBR maps!
    ao_path = os.path.join(texture_dir, "spitfire_camo_ao.png")
    if not fast:
        cache_dir = os.path.expanduser("~/.cache/iron-skies/agy-spitfire/skin_bake")
        os.makedirs(cache_dir, exist_ok=True)
        bake_atlas_ao(painted, ao_path, size=2048)
        import shutil
        shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))

        bake_geometry_buffers(painted, cache_dir, size=4096)

        subprocess.run(
            [
                "python3",
                os.path.join(os.path.dirname(__file__), "build_spitfire_skin.py"),
                cache_dir,
                texture_dir,
            ],
            check=True,
        )

    # Attach final cavity-enriched AO and reload/pack all 4K PBR textures.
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

    seat_fuel_cap(bpy.data.objects["ExteriorStatic"])

    # 5. Scene metadata, save .blend, and export LOD0 GLB.
    scene = bpy.context.scene
    scene["aircraft_id"] = "spitfire-mk9"
    scene["display_name"] = "Supermarine Spitfire LF Mk IX"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG"
    scene["model_variant"] = "LF Mk IXc (MK392 JE-J, May 1944, CC0 MH434 base)"

    from fix_flap_protrusions import repair_scene as repair_flap_protrusions  # noqa: E402
    repair_flap_protrusions("spitfire-mk9")
    bpy.context.preferences.filepaths.save_version = 0
    blend_path = os.path.join(source_dir, "spitfire-mk9.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)

    glb_path = os.path.join(model_dir, "spitfire-mk9_lod0.glb")
    objects = collection_objects(exterior) + collection_objects(cockpit)
    export_glb(glb_path, objects)

    # Print triangle summary
    total_tris = 0
    for obj in objects:
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            total_tris += len(obj.data.loop_triangles)
    print(f"Wrote {glb_path} ({total_tris} tris)")
    print(f"Wrote {blend_path}")


def bake_geometry_buffers(objects: list[bpy.types.Object], out_dir: str, size: int = 4096) -> None:
    """Bake 4K UV-space world Position, Normal, and PartTag buffers via Cycles EMIT.

    Outputs uncompressed float32 `.npy` files (pos.npy, nrm.npy, tag.npy) with
    16 px UV island margin dilation so downstream 4K PBR synthesis has exact
    sub-millimetre 3D coordinates and zero seam bleeding.
    """
    import numpy as np

    # Build a single world-space proxy containing ONLY airframe-material faces,
    # with a vertex-color attribute `part_tag` encoding the structural zone.
    collection = objects[0].users_collection[0]
    copies = []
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

        # Keep only airframe-material faces.
        bm = bmesh.new()
        bm.from_mesh(copy.data)
        drop = [f for f in bm.faces if f.material_index not in airframe_slots]
        if drop:
            bmesh.ops.delete(bm, geom=drop, context="FACES")
        bm.to_mesh(copy.data)
        bm.free()

        # Encode part tag in R channel (0..1 -> tag / 10.0) and mark valid G=1.
        # Tags: 0=fuselage, 1=wing/fillet/details, 2=fabric_tail, 3=spinner,
        #       4=canopy_frame, 5=flap/aileron, 6=gear_door
        name = obj.name
        if name.startswith("Fuselage"):
            base_tag = 0
        elif name in ("Rudder", "ElevatorL", "ElevatorR"):
            base_tag = 2
        elif name.startswith("Canopy"):
            base_tag = 4
        elif name.startswith(("Flap", "Aileron")):
            base_tag = 5
        elif name.startswith("Gear"):
            base_tag = 6
        else:
            base_tag = 1

        col_attr = copy.data.color_attributes.new(name="part_tag", type="FLOAT_COLOR", domain="CORNER")
        mw = copy.matrix_world
        for poly in copy.data.polygons:
            ctr = mw @ poly.center
            t = 3 if (base_tag == 1 and ctr.y > 3.67) else base_tag
            # Also tag fin (tag=7) and tailplane (tag=8) for accurate panel lines & fin flash
            if base_tag == 1 and ctr.y < -3.0:
                t = 7 if abs(ctr.x) < 0.12 and ctr.z > 0.55 else 8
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

    # Configure Cycles CPU EMIT bake (1 sample, 16 px margin).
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

    def run_emit_bake(mat_name: str, setup_fn, out_npy: str, channels: int = 3):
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
        print(f"[spitfire] baked {out_npy} ({arr.shape})")

    def setup_pos(nodes, links, emit):
        # Shift/scale not needed in float32 — raw world metres!
        geom = nodes.new("ShaderNodeNewGeometry")
        # Encode raw world XYZ directly (float32 supports negatives cleanly?
        # Cycles clamps negative Emission to 0! So bias by +10.0 m -> always positive!)
        add = nodes.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        add.inputs[1].default_value = (10.0, 10.0, 10.0)
        links.new(geom.outputs["Position"], add.inputs[0])
        links.new(add.outputs["Vector"], emit.inputs["Color"])

    def setup_nrm(nodes, links, emit):
        geom = nodes.new("ShaderNodeNewGeometry")
        # Bias normal [-1, 1] -> [0, 1] so Cycles never clamps negative values!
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


if __name__ == "__main__":
    main()
