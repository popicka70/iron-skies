"""Build the photoreal Messerschmitt Me 262 A-1a exterior from the CC0 mgg8 base mesh.

Reproducible pipeline:
  1. Imports the CC0 1.0 Me 262 mesh by `mgg8`
     (`art/reference-models/me262-a2a-mgg8/messerschmitt_me_262_a-2a.glb`).
  2. Transforms from its `-Y` nose ground stance into the Iron Skies Blender
     frame (`+Y` nose, `+X` starboard, `+Z` up, origin at CoG), aligned to
     `me262-a1a_cockpit.glb` (`NOSE_Y = 3.95`, `Z_SHIFT = -1.860`) and
     `aircraft.json` tricycle gear height.
  3. Strips all old 3D marking/swastika/Werknummer decal geometry, separates
     every moving control surface (`FlapL/R`, `AileronL/R`, `ElevatorL/R`,
     `Rudder`), splits the fuselage cleanly into `FuselageFront` /
     `FuselageCenter` / `FuselageRear` with seamless transferred normals, splits
     clear glazing into fixed `Canopy` + opening `CanopyHood`, separates the
     tricycle `GearMainL/R` (with `GearOleoL/R` + `GearWheelL/R`) and `GearTail`
     (nose gear with `GearWheelTail`), converts the nose to Me 262 A-1a 4x
     30 mm MK 108 configuration with ventral ejection chutes, builds 32-blade
     Jumo 004B compressor rotors (`PropellerL/R` -> `CompressorL/R`) + Riedel
     starter cones + exhaust `Zwiebel` nozzles, carves recessed RLM 02 main and
     nose wheel wells with ribs/jacks/doors, and applies curvature-preserving
     decimation to hit the LOD0 budget (~54k tris).
  4. Packs all painted airframe surfaces into a single 4K UV atlas, bakes
     world-space AO and 4K world geometry buffers, and synthesises 4K photoreal
     PBR albedo / normal / ORM / AO maps (W.Nr. 500071 "White 3", 9./JG 7,
     April 1945, RLM 81/82/76 + JG 7 tail band, zero swastikas) via
     `build_me262_skin.py`.

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_me262.py

Fast geometry-only test (skips 4K texture bakes):
    AIRCRAFT_FAST=1 flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_me262.py

Outputs:
    game/assets/aircraft/me262-a1a/model/me262-a1a_lod0.glb
    art/aircraft/me262-a1a/me262-a1a.blend
"""

from __future__ import annotations

import math
import os
import subprocess
import sys
from pathlib import Path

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

# ---------------------------------------------------------------------------
# Authoritative dimensions & frame constants
# ---------------------------------------------------------------------------

ID = "me262-a1a"
SPAN = 12.60
LENGTH = 10.60

# Raw mgg8 GLB faces -Y with +Z up and sits level on its tricycle gear (Z_min = 0).
# Shifting nose tip to +3.95 m (shift_y = -1.348) and Z by -1.860 m aligns the
# canopy windscreen bow (Y=-0.064) and crown (Z=+0.855) directly with
# me262-a1a_cockpit.glb (bow Y=-0.060, crown Z=+0.855, eye Y=-0.560, Z=+0.747).
NOSE_Y = 3.95
Z_SHIFT = -1.860

# Static oleo extension (m) downward so all 3 tricycle tyres sit level at
# Z = -1.925 m (flush on Gallery apron and matching aircraft.json static spring
# equilibrium on the runway).
MAIN_GEAR_STATIC_EXTEND_M = 0.065
NOSE_GEAR_STATIC_EXTEND_M = 0.065

# Fuselage cutaway slice planes (Blender Y) enclosing me262-a1a_cockpit.glb [-1.16, +0.52].
FUSELAGE_CUT_FRONT_Y = 0.54
FUSELAGE_CUT_REAR_Y = -1.20

# Canopy fixed windscreen / opening hood / fixed rear glazing split planes.
CANOPY_WIND_SPLIT_Y = -0.064
CANOPY_REAR_SPLIT_Y = -0.980

# ---------------------------------------------------------------------------
# Compatibility exports for build_me262_cockpit.py (preserved untouched)
# ---------------------------------------------------------------------------

COG_S = 3.85
THRUST_Z = -0.15
BP = None


def _ensure_bp():
    global BP
    if BP is None:
        BP = Blueprint(ID, nose_y=COG_S, thrust_z=THRUST_Z)
    return BP


def y(s: float) -> float:
    return COG_S - s


def z(raw: float) -> float:
    return raw + (THRUST_Z + 0.35)


WINDSCREEN_BOW = 1
REAR_BOW = 5
CANOPY_SECTIONS = (
    # station, sill half-width, sill height, shoulder X/Z, crown X/Z (model m)
    (3.34, .163, .535, .148, .542, .111, .547),
    (3.91, .298, .572, .225, .725, .104, .805),
    (4.01, .313, .581, .244, .760, .112, .833),
    (4.19, .327, .599, .258, .789, .120, .855),
    (4.43, .327, .624, .250, .789, .121, .854),
    (4.63, .312, .646, .232, .775, .119, .832),
    (4.84, .253, .675, .188, .748, .088, .786),
    (5.00, .132, .688, .110, .708, .060, .727),
)


def canopy_sections():
    return [[(-w, y(s), base), (-x, y(s), shoulder), (-t, y(s), top),
             (t, y(s), top), (x, y(s), shoulder), (w, y(s), base)]
            for s, w, base, x, shoulder, t, top in CANOPY_SECTIONS]


def canopy_faces(count):
    return [(i * 6 + j, i * 6 + j + 1, (i + 1) * 6 + j + 1, (i + 1) * 6 + j)
            for i in range(count - 1) for j in range(5)]


def canopy_members(sections):
    for name, i, radius in (("Foot", 0, .010), ("Windscreen", WINDSCREEN_BOW, .015),
                            ("HoodRear", REAR_BOW, .014), ("Tail", len(sections) - 1, .010)):
        yield name, sections[i], radius
    for j, side in ((0, "L"), (5, "R")):
        yield f"Sill{side}", [r[j] for r in sections], .012
    for j, side in ((2, "L"), (3, "R")):
        yield f"WindscreenPost{side}", [r[j] for r in sections[:WINDSCREEN_BOW + 1]], .012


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


def extract_islands(obj: bpy.types.Object, weld_dist: float = 0.0002, palette_name: str = "Image_6"):
    """Return topological connected components of *obj* after welding split seams."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    uv_layer = bm.loops.layers.uv.active
    if weld_dist > 0.0:
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld_dist)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    pal_img = bpy.data.images.get(palette_name)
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


def _fix_winding_bm(bm: bmesh.types.BMesh, flip_open_radial: bool = False) -> None:
    """Enforce consistent shared-edge winding and outward signed volume per connected island."""
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-5)
    bmesh.ops.dissolve_degenerate(bm, dist=1e-6, edges=bm.edges[:])
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    bm.normal_update()

    # Connected components via manifold (2-face) shared edges
    visited: set[int] = set()
    for seed in bm.faces:
        if seed.index in visited:
            continue
        comp: list[bmesh.types.BMFace] = []
        queue = [seed]
        visited.add(seed.index)
        while queue:
            f = queue.pop(0)
            comp.append(f)
            for e in f.edges:
                if len(e.link_faces) != 2:
                    continue
                other = e.link_faces[0] if e.link_faces[1] is f else e.link_faces[1]
                if other.index in visited:
                    continue
                # Check if f and other traverse e in the SAME direction (inconsistent winding)
                l0, l1 = e.link_loops[0], e.link_loops[1]
                if l0.vert == l1.vert:
                    other.normal_flip()
                visited.add(other.index)
                queue.append(other)

        if not comp:
            continue
        bm.normal_update()
        comp_verts = {v for f in comp for v in f.verts}
        comp_edges = {e for f in comp for e in f.edges}
        n_bedg = sum(1 for e in comp_edges if len(e.link_faces) == 1)
        ctr = sum((v.co for v in comp_verts), Vector()) / max(len(comp_verts), 1)

        # Signed volume relative to island centroid (exact for closed shells, robust for near-closed shells)
        sv = 0.0
        for f in comp:
            vs = [v.co - ctr for v in f.verts]
            for k in range(1, len(vs) - 1):
                sv += vs[0].dot(vs[k].cross(vs[k + 1])) / 6.0

        is_near_closed = n_bedg <= max(16, int(0.15 * len(comp_edges)))
        if is_near_closed and sv < -1e-7:
            for f in comp:
                f.normal_flip()
        elif not is_near_closed and flip_open_radial:
            rad = sum(f.calc_area() * f.normal.dot(f.calc_center_median() - ctr) for f in comp)
            if rad < -1e-5:
                for f in comp:
                    f.normal_flip()
    bm.normal_update()


def fix_winding_per_island(obj: bpy.types.Object, flip_open_radial: bool = False) -> None:
    """Fix shared-edge winding flips and inside-out closed/near-closed islands on *obj*."""
    if obj is None or obj.type != "MESH" or len(obj.data.polygons) == 0:
        return
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    _fix_winding_bm(bm, flip_open_radial=flip_open_radial)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def _clean_surface_manifold(obj: bpy.types.Object) -> None:
    """Remove duplicate/zero-area faces, trim non-manifold internal fins, and fill tiny boundary holes."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.0004)
    bmesh.ops.dissolve_degenerate(bm, dist=1e-4, edges=bm.edges[:])
    # Delete exact duplicate-vertex faces
    seen: set[frozenset[int]] = set()
    dup_faces = []
    for f in bm.faces:
        key = frozenset(v.index for v in f.verts)
        if key in seen or f.calc_area() < 1e-7:
            dup_faces.append(f)
        else:
            seen.add(key)
    if dup_faces:
        bmesh.ops.delete(bm, geom=dup_faces, context="FACES")

    # Iteratively prune stray internal fin faces attached to >2-face non-manifold edges
    for _ in range(12):
        bm.edges.ensure_lookup_table()
        bm.faces.ensure_lookup_table()
        nm_edges = [e for e in bm.edges if len(e.link_faces) > 2]
        if not nm_edges:
            break
        to_drop = set()
        for e in nm_edges:
            # Prefer dropping the smallest face (or one with boundary edges) attached to this non-manifold edge
            cands = [f for f in e.link_faces if f not in to_drop]
            if len(cands) <= 2:
                continue
            cands.sort(key=lambda f: (
                -sum(1 for fe in f.edges if fe.is_boundary),
                f.calc_area(),
            ))
            to_drop.add(cands[0])
        if not to_drop:
            break
        bmesh.ops.delete(bm, geom=list(to_drop), context="FACES")

    # Fill open boundary loops so surface stays watertight
    for _ in range(3):
        bdy = [e for e in bm.edges if e.is_boundary]
        if not bdy:
            break
        res = bmesh.ops.holes_fill(bm, edges=bdy, sides=0)
        new_ngons = [f for f in res.get("faces", []) if len(f.verts) > 4]
        if new_ngons:
            bmesh.ops.triangulate(bm, faces=new_ngons)

    _fix_winding_bm(bm, flip_open_radial=False)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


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
    clean_manifold: bool = False,
) -> bpy.types.Object:
    """Create a Blender mesh object from a list of island dicts with outward normals per island."""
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

    bm = bmesh.new()
    bm.from_mesh(mesh)
    _fix_winding_bm(bm, flip_open_radial=False)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    obj.location = pivot
    if mat is not None:
        obj.data.materials.append(mat)

    if smooth:
        for poly in obj.data.polygons:
            poly.use_smooth = True

    if decimate_ratio < 0.999:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        mod = obj.modifiers.new("Decimate", "DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = decimate_ratio
        mod.use_collapse_triangulate = False
        bpy.ops.object.modifier_apply(modifier=mod.name)
        # Re-verify winding & outward signed volume after Decimate collapse!
        fix_winding_per_island(obj, flip_open_radial=False)

    if clean_manifold:
        _clean_surface_manifold(obj)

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


def _bisect_segment(
    src_obj: bpy.types.Object,
    donor_obj: bpy.types.Object | None,
    seg_name: str,
    y_lo: float | None,
    y_hi: float | None,
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
    pivot: Vector = Vector((0.0, 0.0, 0.0)),
    cap_holes: bool = False,
) -> bpy.types.Object:
    bm = bmesh.new()
    bm.from_mesh(src_obj.data)
    if y_hi is not None:
        geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
        bmesh.ops.bisect_plane(
            bm, geom=geom, plane_co=(0.0, y_hi, 0.0), plane_no=(0.0, 1.0, 0.0),
            clear_outer=True, clear_inner=False,
        )
    if y_lo is not None:
        geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
        bmesh.ops.bisect_plane(
            bm, geom=geom, plane_co=(0.0, y_lo, 0.0), plane_no=(0.0, -1.0, 0.0),
            clear_outer=True, clear_inner=False,
        )
    if cap_holes:
        boundary = [e for e in bm.edges if e.is_boundary]
        if boundary:
            bmesh.ops.holes_fill(bm, edges=boundary, sides=0)
    _fix_winding_bm(bm, flip_open_radial=False)
    for v in bm.verts:
        v.co -= pivot
    mesh = bpy.data.meshes.new(seg_name)
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = True
    seg = bpy.data.objects.new(seg_name, mesh)
    collection.objects.link(seg)
    seg.location = pivot
    if mat is not None:
        seg.data.materials.append(mat)
    if donor_obj is not None:
        bpy.ops.object.select_all(action="DESELECT")
        seg.select_set(True)
        bpy.context.view_layer.objects.active = seg
        dt = seg.modifiers.new("SeamlessNormals", "DATA_TRANSFER")
        dt.object = donor_obj
        dt.use_loop_data = True
        dt.data_types_loops = {"CUSTOM_NORMAL"}
        dt.loop_mapping = "POLYINTERP_NEAREST"
        bpy.ops.object.modifier_apply(modifier=dt.name)
    return seg


def slice_fuselage(
    fuselage_obj: bpy.types.Object,
    y_front: float,
    y_rear: float,
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
):
    """Bisect *fuselage_obj* at y_front and y_rear with seamless transferred normals."""
    donor = fuselage_obj.copy()
    donor.data = fuselage_obj.data.copy()
    donor.name = "FuselageNormalDonor"
    collection.objects.link(donor)

    front = _bisect_segment(fuselage_obj, donor, "FuselageFront", y_front, None, collection, mat)
    center = _bisect_segment(fuselage_obj, donor, "FuselageCenter", y_rear, y_front, collection, mat)
    rear = _bisect_segment(fuselage_obj, donor, "FuselageRear", None, y_rear, collection, mat)

    bpy.data.objects.remove(donor, do_unlink=True)
    bpy.data.objects.remove(fuselage_obj, do_unlink=True)
    return front, center, rear


# ---------------------------------------------------------------------------
# Island classification for mgg8 Me 262
# ---------------------------------------------------------------------------


def classify_airframe(islands: list[dict]) -> dict[str, list[dict]]:
    """Classify every topological island of joined mgg8 airframe (Object_4+5+11)."""
    groups: dict[str, list[dict]] = {
        "fuselage": [],
        "wings": [],
        "tailplane": [],
        "fin": [],
        "rudder": [],
        "flap_l": [],
        "flap_r": [],
        "aileron_l": [],
        "aileron_r": [],
        "elevator_l": [],
        "elevator_r": [],
    }
    for isl in islands:
        if isl["n_faces"] < 10:
            continue
        ctr = isl["ctr"]
        hi = isl["max"]
        sz = isl["size"]

        if sz.y > 9.0:
            groups["fuselage"].append(isl)
        elif sz.x > 11.0:
            groups["wings"].append(isl)
        elif 3.0 < sz.x < 4.5 and ctr.y < -4.0:
            groups["tailplane"].append(isl)
        elif ctr.y < -4.5 and hi.z > 1.3 and sz.y > 1.5 and abs(ctr.x) < 0.2:
            groups["fin"].append(isl)
        elif ctr.y < -5.8 and sz.y < 1.0 and hi.z > 1.0 and abs(ctr.x) < 0.2:
            groups["rudder"].append(isl)
        elif abs(ctr.x) > 4.0 and sz.x > 1.5:
            groups["aileron_l" if ctr.x < 0 else "aileron_r"].append(isl)
        elif 0.8 < abs(ctr.x) < 4.2 and sz.x > 0.5 and -2.5 < ctr.y < 0.0:
            groups["flap_l" if ctr.x < 0 else "flap_r"].append(isl)
        elif ctr.y < -5.0 and 0.4 < abs(ctr.x) < 1.8 and sz.x > 1.0:
            groups["elevator_l" if ctr.x < 0 else "elevator_r"].append(isl)

    return groups


def classify_hardware(islands: list[dict]) -> dict[str, list[dict]]:
    """Classify every topological island of shifted mgg8 `Object_9` mesh."""
    groups: dict[str, list[dict]] = {
        "drop_decals": [],
        "cockpit_liner": [],
        "mk108_ports": [],
        "mk108_barrels": [],
        "nose_louvers": [],
        "exhaust_shroud": [],
        "exhaust_bullet": [],
        "intake_cone": [],
        "riedel_bullet": [],
        "intake_struts": [],
        "canopy_wind_bow": [],
        "canopy_hood_bow": [],
        "canopy_rails": [],
        "canopy_fixed_frames": [],
        "gear_main_l_tyre": [],
        "gear_main_r_tyre": [],
        "gear_main_l_hub": [],
        "gear_main_r_hub": [],
        "gear_main_l_strut": [],
        "gear_main_r_strut": [],
        "gear_main_l_door": [],
        "gear_main_r_door": [],
        "gear_nose_tyre": [],
        "gear_nose_hub": [],
        "gear_nose_strut": [],
        "pitot_and_aerial": [],
        "cockpit_interior_ext": [],
        "cockpit_dials": [],
        "cockpit_dark": [],
    }
    for isl in islands:
        nf = isl["n_faces"]
        ctr = isl["ctr"]
        lo = isl["min"]
        hi = isl["max"]
        sz = isl["size"]
        rgb = isl["rgb"]

        # 1. Drop all 3D decals / tail swastika / Werknummer / badges
        is_tail_swastika = ctr.y < -5.2 and hi.z > 0.70 and abs(ctr.x) < 0.10 and nf >= 500
        is_fin_wnr = ctr.y < -5.2 and lo.z > 0.50 and abs(ctr.x) < 0.10 and sz.z < 0.18
        is_fuse_cross = -4.0 < ctr.y < -2.5 and sz.y > 0.20 and sz.z > 0.20 and 0.30 < abs(ctr.x) < 0.80
        is_wing_cross = abs(ctr.x) > 3.5 and -1.8 < ctr.y < 0.0 and sz.z < 0.15
        is_nose_badge = 0.6 < ctr.y < 1.5 and abs(ctr.x) > 0.35 and sz.y > 0.05 and nf >= 200
        is_aft_code = -3.4 < ctr.y < -2.6 and 0.35 < abs(ctr.x) < 0.80
        is_side_stencil = -0.75 < ctr.x < -0.55 and -0.60 < ctr.y < 0.0 and sz.y < 0.25
        if (
            is_tail_swastika or is_fin_wnr or is_fuse_cross or is_wing_cross
            or is_nose_badge or is_aft_code or is_side_stencil
        ):
            groups["drop_decals"].append(isl)
            continue

        # 2. Large internal cockpit liner + wheel well box (keep only upper cockpit walls)
        if nf >= 3000:
            groups["cockpit_liner"].append(isl)
            continue

        # 3. 4x 30 mm MK 108 cannon ports & internal barrels
        if ctr.y > 2.8 and abs(ctr.x) > 0.34 and sz.y < 0.20:
            groups["mk108_ports"].append(isl)
            continue
        if ctr.y > 2.5 and 0.18 < abs(ctr.x) < 0.35 and sz.y > 0.40:
            groups["mk108_barrels"].append(isl)
            continue

        # 4. Nose side ventilation louvers
        if 1.6 < ctr.y < 2.4 and abs(ctr.x) > 0.55 and sz.y < 0.20:
            groups["nose_louvers"].append(isl)
            continue

        # 5. Jumo 004B nacelle intake & exhaust internals
        if 1.8 < abs(ctr.x) < 2.6:
            if ctr.y < -1.2:
                if sz.x > 0.40:
                    groups["exhaust_shroud"].append(isl)
                else:
                    groups["exhaust_bullet"].append(isl)
            elif ctr.y > 1.0:
                if sz.x > 0.35:
                    groups["intake_cone"].append(isl)
                elif sz.x > 0.15:
                    groups["riedel_bullet"].append(isl)
                else:
                    groups["intake_struts"].append(isl)
            else:
                # Main gear doors attached near wing root |x|≈1.54 are outside 1.8,
                # so anything else in 1.8..2.6 is nacelle hardware
                groups["intake_struts"].append(isl)
            continue

        # 6. Main landing gear (L/R)
        if 0.8 < abs(ctr.x) < 1.8 and -1.0 < ctr.y < 0.5 and ctr.z < -0.35:
            side = "l" if ctr.x < 0 else "r"
            if nf >= 1500:
                groups[f"gear_main_{side}_tyre"].append(isl)
            elif 300 <= nf < 1500:
                groups[f"gear_main_{side}_hub"].append(isl)
            elif sz.y > 0.35 and nf < 50:
                groups[f"gear_main_{side}_door"].append(isl)
            else:
                groups[f"gear_main_{side}_strut"].append(isl)
            continue

        # 7. Nose landing gear
        if ctr.y > 2.5 and ctr.z < -0.35:
            if nf >= 1500:
                groups["gear_nose_tyre"].append(isl)
            elif 300 <= nf < 1500:
                groups["gear_nose_hub"].append(isl)
            elif abs(ctr.x) > 0.10 and sz.y > 0.35 and nf < 50:
                # Replace mgg8 single port door with symmetric twin nose bay doors
                groups["drop_decals"].append(isl)
            else:
                groups["gear_nose_strut"].append(isl)
            continue

        # 8. Pitot tube, DF loop aerial, ventral FuG 25a / Morane whip
        if (
            ctr.x < -5.5
            or (abs(ctr.x) < 0.05 and -3.4 < ctr.y < -2.8 and ctr.z > 0.30)
            or (abs(ctr.x) < 0.05 and ctr.y < -2.0 and ctr.z < -0.45)
        ):
            groups["pitot_and_aerial"].append(isl)
            continue

        # 9. Canopy framing (rails, windscreen bow, hood rear bow, tail bow, windscreen posts)
        if sz.y > 2.0 and abs(ctr.x) > 0.15 and ctr.z > 0.25:
            groups["canopy_rails"].append(isl)
            continue
        if abs(ctr.y - CANOPY_WIND_SPLIT_Y) < 0.12 and sz.x > 0.50 and ctr.z > 0.30:
            groups["canopy_wind_bow"].append(isl)
            continue
        if abs(ctr.y - CANOPY_REAR_SPLIT_Y) < 0.12 and sz.x > 0.50 and ctr.z > 0.30:
            groups["canopy_hood_bow"].append(isl)
            continue
        if (
            (ctr.y > 0.35 and ctr.z > 0.35 and sz.x > 0.40)
            or (ctr.y < -1.85 and ctr.z > 0.35)
            or (-0.10 < ctr.y < 0.50 and ctr.z > 0.45 and 0.08 < abs(ctr.x) < 0.30)
        ):
            groups["canopy_fixed_frames"].append(isl)
            continue

        # 10. Cockpit interior visible in exterior views
        if rgb[0] > 0.90 and rgb[1] < 0.42:
            groups["cockpit_dials"].append(isl)
        elif rgb[2] < 0.05 and rgb[1] < 0.55:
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
        box("LegacyFloor", (0.0, -0.50, -0.32), (0.56, 1.10, 0.04), cockpit_col, mats["interior"]),
        box("LegacyPanel", (0.0, 0.05, 0.30), (0.44, 0.04, 0.16), cockpit_col, mats["cockpit_dark"]),
        box("LegacySeat", (0.0, -0.92, -0.04), (0.40, 0.06, 0.44), cockpit_col, mats["leather"]),
    ]
    static = join_meshes("CockpitStatic", parts, cockpit_col)
    parent_keep(static, root)
    needles = [
        ("NeedleAirspeed", (-0.11, 0.025, 0.33), 0.022),
        ("NeedleAltimeter", (0.00, 0.025, 0.33), 0.022),
        ("NeedleRpm", (0.11, 0.025, 0.33), 0.022),
        ("NeedleManifold", (-0.11, 0.025, 0.27), 0.018),
        ("NeedleCoolant", (0.00, 0.025, 0.27), 0.018),
        ("NeedleFuel", (0.11, 0.025, 0.27), 0.018),
        ("NeedleOil", (0.18, 0.025, 0.27), 0.016),
    ]
    for nname, pos, length in needles:
        nd = gauge_needle(nname, pos, length, cockpit_col, mats["needle"])
        parent_keep(nd, root)
    return root


# ---------------------------------------------------------------------------
# Materials
# ---------------------------------------------------------------------------


def create_materials(texture_dir: str) -> dict[str, bpy.types.Material]:
    paint_path = os.path.join(texture_dir, "me262_paint_albedo.png")
    normal_path = os.path.join(texture_dir, "me262_camo_normal.png")
    orm_path = os.path.join(texture_dir, "me262_camo_orm.png")

    for path, rgba in (
        (paint_path, [0.28, 0.30, 0.25, 1.0]),
        (normal_path, [0.5, 0.5, 1.0, 1.0]),
        (orm_path, [1.0, 0.55, 0.03, 1.0]),
    ):
        if not os.path.exists(path):
            img = bpy.data.images.new(os.path.basename(path), 8, 8)
            img.pixels = rgba * 64
            img.filepath_raw = path
            img.file_format = "PNG"
            img.save()

    airframe = image_material(
        "airframe",
        paint_path,
        normal_path,
        roughness=1.0,
        metallic=1.0,
        uv_scale=1.0,
        orm_path=orm_path,
    )
    for node in airframe.node_tree.nodes:
        if node.type == "NORMAL_MAP":
            node.inputs["Strength"].default_value = 0.85

    return {
        "airframe": airframe,
        "hot_steel": material("hot_steel", (0.105, 0.072, 0.062), roughness=0.48, metallic=0.80),
        "exhaust_bore": material("exhaust_bore", (0.007, 0.007, 0.008), roughness=0.95, metallic=0.0),
        "gun_metal": material("gun_metal", (0.062, 0.066, 0.072), roughness=0.35, metallic=0.84),
        "compressor_blade": material("compressor_blade", (0.34, 0.36, 0.38), roughness=0.32, metallic=0.86),
        "metal_strut": material("metal_strut", (0.145, 0.148, 0.125), roughness=0.46, metallic=0.35),
        "metal_hub": material("metal_hub", (0.045, 0.047, 0.045), roughness=0.42, metallic=0.65),
        "chrome": material("chrome", (0.76, 0.78, 0.80), roughness=0.14, metallic=0.95),
        "tyre": material("tyre", (0.032, 0.031, 0.030), roughness=0.84, metallic=0.0),
        "tyre_tread": material("tyre_tread", (0.060, 0.056, 0.049), roughness=0.93, metallic=0.0),
        "wheel_well": material("wheel_well", (0.125, 0.130, 0.105), roughness=0.68, metallic=0.14, double_sided=True),
        "wheel_well_rib": material("wheel_well_rib", (0.165, 0.170, 0.140), roughness=0.56, metallic=0.30, double_sided=True),
        "hydraulic_brass": material("hydraulic_brass", (0.36, 0.21, 0.075), roughness=0.38, metallic=0.78),
        "dark": material("dark", (0.032, 0.034, 0.036), roughness=0.68, metallic=0.20),
        "glass": material("glass", (0.44, 0.56, 0.58), roughness=0.05, metallic=0.06, alpha=0.14, double_sided=True),
        "port_lens": material("port_lens", (0.42, 0.014, 0.010), roughness=0.12, metallic=0.15),
        "starboard_lens": material("starboard_lens", (0.012, 0.28, 0.095), roughness=0.12, metallic=0.15),
        "tail_lens": material("tail_lens", (0.85, 0.84, 0.78), roughness=0.12, metallic=0.10),
        "interior": material("interior", (0.080, 0.086, 0.084), roughness=0.74, metallic=0.06),
        "cockpit_dark": material("cockpit_dark", (0.018, 0.019, 0.018), roughness=0.78, metallic=0.08),
        "leather": material("leather", (0.075, 0.032, 0.018), roughness=0.66, metallic=0.02),
        "gauge_face": material("gauge_face", (0.35, 0.35, 0.33), roughness=0.55, metallic=0.05),
        "needle": material("needle", (0.82, 0.82, 0.76), roughness=0.45, metallic=0.10),
    }


# ---------------------------------------------------------------------------
# Recessed Me 262 main & nose wheel wells + Jumo 004B internals
# ---------------------------------------------------------------------------


def _surface_z(bvh: BVHTree, x: float, y: float, z_lo_fb: float = -0.80, z_hi_fb: float = -0.20) -> tuple[float, float]:
    h_lo, _, _, _ = bvh.ray_cast(Vector((x, y, -2.5)), Vector((0.0, 0.0, 1.0)), 5.0)
    h_hi, _, _, _ = bvh.ray_cast(Vector((x, y, 2.5)), Vector((0.0, 0.0, -1.0)), 5.0)
    z_lo = h_lo.z if h_lo is not None else z_lo_fb
    z_hi = h_hi.z if h_hi is not None else z_hi_fb
    return z_lo, z_hi


def _make_flush_patch(
    name: str,
    grid_xy: list[list[tuple[float, float]]],
    bvh: BVHTree,
    z_fb: float,
    exterior: bpy.types.Collection,
    mat: bpy.types.Material,
    z_pad_out: float = 0.0025,
    thick: float = 0.012,
    seam_col: int | None = None,
) -> bpy.types.Object:
    """Build a watertight belly-contoured cover plate sampled onto *bvh*."""
    n_r = len(grid_xy)
    n_c = len(grid_xy[0])
    verts: list[tuple[float, float, float]] = []
    # Outer (bottom, -Z) layer then inner (top, +Z) layer
    for r in range(n_r):
        for c in range(n_c):
            px, py = grid_xy[r][c]
            zlo, _ = _surface_z(bvh, px, py, z_lo_fb=z_fb)
            groove = 0.0025 if (seam_col is not None and c == seam_col) else 0.0
            verts.append((px, py, zlo - z_pad_out + groove))
    for r in range(n_r):
        for c in range(n_c):
            px, py = grid_xy[r][c]
            zlo, _ = _surface_z(bvh, px, py, z_lo_fb=z_fb)
            verts.append((px, py, zlo + thick))
    off = n_r * n_c
    faces: list[tuple[int, int, int, int]] = []
    for r in range(n_r - 1):
        for c in range(n_c - 1):
            a = r * n_c + c
            b = a + 1
            d = (r + 1) * n_c + c
            e = d + 1
            faces.append((a, d, e, b))
            faces.append((off + a, off + b, off + e, off + d))
    # Perimeter side walls
    for c in range(n_c - 1):
        faces.append((c, c + 1, off + c + 1, off + c))
        r0 = (n_r - 1) * n_c
        faces.append((r0 + c + 1, r0 + c, off + r0 + c, off + r0 + c + 1))
    for r in range(n_r - 1):
        a = r * n_c
        b = (r + 1) * n_c
        faces.append((b, a, off + a, off + b))
        a2 = r * n_c + (n_c - 1)
        b2 = (r + 1) * n_c + (n_c - 1)
        faces.append((a2, b2, off + b2, off + a2))
    obj = mesh_object(name, verts, faces, exterior, mat, smooth=True)
    fix_winding_per_island(obj, flip_open_radial=False)
    es = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    es.use_edge_angle = True
    es.split_angle = math.radians(35.0)
    es.use_edge_sharp = False
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=es.name)
    return obj


def _make_flush_disc(
    name: str,
    cx: float,
    cy: float,
    radius: float,
    bvh: BVHTree,
    z_fb: float,
    exterior: bpy.types.Collection,
    mat: bpy.types.Material,
    n_seg: int = 28,
    n_rad: int = 4,
    z_pad_out: float = 0.0025,
    thick: float = 0.012,
) -> bpy.types.Object:
    """Build a watertight circular belly-contoured cover plate sampled onto *bvh*."""
    zlo_c, _ = _surface_z(bvh, cx, cy, z_lo_fb=z_fb)
    # Index 0: outer center, 1..n_rad*n_seg: outer rings
    # Index off: inner center, off+1..: inner rings
    outer_pts = [(cx, cy, zlo_c - z_pad_out)]
    inner_pts = [(cx, cy, zlo_c + thick)]
    for kr in range(1, n_rad + 1):
        rr = radius * kr / n_rad
        for i in range(n_seg):
            ang = math.tau * i / n_seg
            px = cx + rr * math.cos(ang)
            py = cy + rr * math.sin(ang)
            zlo, _ = _surface_z(bvh, px, py, z_lo_fb=z_fb)
            outer_pts.append((px, py, zlo - z_pad_out))
            inner_pts.append((px, py, zlo + thick))
    off = len(outer_pts)
    verts = outer_pts + inner_pts
    faces = []
    # Center fans
    for i in range(n_seg):
        ni = (i + 1) % n_seg
        faces.append((0, 1 + ni, 1 + i))
        faces.append((off, off + 1 + i, off + 1 + ni))
    # Concentric quads
    for kr in range(n_rad - 1):
        r0 = 1 + kr * n_seg
        r1 = 1 + (kr + 1) * n_seg
        for i in range(n_seg):
            ni = (i + 1) % n_seg
            faces.append((r0 + i, r0 + ni, r1 + ni, r1 + i))
            faces.append((off + r0 + i, off + r1 + i, off + r1 + ni, off + r0 + ni))
    # Outer rim wall
    r_last = 1 + (n_rad - 1) * n_seg
    for i in range(n_seg):
        ni = (i + 1) % n_seg
        faces.append((r_last + i, r_last + ni, off + r_last + ni, off + r_last + i))
    obj = mesh_object(name, verts, faces, exterior, mat, smooth=True)
    fix_winding_per_island(obj, flip_open_radial=False)
    es = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    es.use_edge_angle = True
    es.split_angle = math.radians(35.0)
    es.use_edge_sharp = False
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=es.name)
    return obj


def carve_and_build_wheel_wells(
    fuselage_front: bpy.types.Object,
    fuselage_center: bpy.types.Object,
    wing_obj: bpy.types.Object,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[list[bpy.types.Object], dict[str, bpy.types.Object]]:
    """Carve recessed Me 262 main wheel bays (belly + wing root) and forward
    nose wheel bay, build RLM 02 liners, ribs, retract jacks & hydraulic lines,
    and sample flush stowed bay covers onto the intact hull BVHs BEFORE carving."""
    well_parts: list[bpy.types.Object] = []
    stowed_covers: dict[str, bpy.types.Object] = {}

    # Build combined BVH of fuselage_center + wing_obj for main wheel well surface heights
    verts_comb: list[Vector] = []
    tris_comb: list[tuple[int, int, int]] = []
    for obj in (fuselage_center, wing_obj):
        obj.data.calc_loop_triangles()
        off = len(verts_comb)
        verts_comb.extend(obj.matrix_world @ v.co for v in obj.data.vertices)
        tris_comb.extend((t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off) for t in obj.data.loop_triangles)
    bvh_main = BVHTree.FromPolygons(verts_comb, tris_comb, all_triangles=True)

    # Sample flush closed main-bay covers onto intact belly/wing BVH BEFORE carving!
    for sign, sfx in ((-1.0, "L"), (1.0, "R")):
        disc = _make_flush_disc(
            f"GearStowedDisc{sfx}", sign * 0.44, -0.34, 0.440,
            bvh_main, -0.78, exterior, mats["airframe"],
        )
        t_xs = [sign * (0.70 + (1.52 - 0.70) * k / 6.0) for k in range(7)]
        if sign < 0:
            t_xs = list(reversed(t_xs))
        t_ys = [-0.490 + (-0.190 - (-0.490)) * r / 4.0 for r in range(5)]
        t_grid = [[(px, py) for px in t_xs] for py in t_ys]
        trough = _make_flush_patch(
            f"GearStowedTrough{sfx}", t_grid, bvh_main, -0.74, exterior, mats["airframe"],
        )
        stowed_covers[sfx] = join_meshes(f"GearStowedCover{sfx}", [disc, trough], exterior)

    # Main wheel bays: circular tyre recess at |x|=0.44, y=-0.34, R=0.39 + leg trough to |x|=1.46
    def _in_main_well(x: float, y: float, pad: float = 0.0) -> bool:
        ax = abs(x)
        if math.hypot(ax - 0.44, y + 0.34) < (0.39 + pad):
            return True
        if (0.78 - pad) < ax < (1.46 + pad) and abs(y + 0.34) < (0.115 + pad):
            return True
        return False

    for target in (fuselage_center, wing_obj):
        bm = bmesh.new()
        bm.from_mesh(target.data)
        bm.faces.ensure_lookup_table()
        for _ in range(2):
            sub_edges = set()
            for f in bm.faces:
                if f.normal.z >= -0.35:
                    continue
                ctr = f.calc_center_median()
                if _in_main_well(ctr.x, ctr.y, pad=0.14):
                    for e in f.edges:
                        sub_edges.add(e)
            if sub_edges:
                bmesh.ops.subdivide_edges(bm, edges=list(sub_edges), cuts=1, use_grid_fill=True)
                bmesh.ops.triangulate(bm, faces=bm.faces)
            bm.faces.ensure_lookup_table()
        del_faces = [
            f for f in bm.faces
            if f.normal.z < -0.35 and all(_in_main_well(v.co.x, v.co.y, pad=-0.006) for v in f.verts)
        ]
        if del_faces:
            bmesh.ops.delete(bm, geom=del_faces, context="FACES")
        bm.to_mesh(target.data)
        bm.free()
        target.data.update()

    for sign, sfx in ((-1.0, "L"), (1.0, "R")):
        cx, cy, rad = sign * 0.44, -0.34, 0.410
        zlo_c, zhi_c = _surface_z(bvh_main, cx, cy)
        # Keep wheel-bay roof strictly BELOW upper wing/fuselage skin so looking from BOTTOM
        # hits the opaque downward-facing bay ceiling before any upper airframe face!
        bay_roof_z = min(zhi_c - 0.055, zlo_c + 0.175)

        n_seg = 24
        liner_verts, liner_faces, roof_verts, lip_verts, lip_faces = [], [], [], [], []
        for i in range(n_seg):
            ang = math.tau * i / n_seg
            px = cx + rad * math.cos(ang)
            py = cy + rad * math.sin(ang)
            zlo, zhi = _surface_z(bvh_main, px, py)
            z_bot = zlo - 0.003
            z_top = min(zhi - 0.045, zlo + 0.175)
            liner_verts.append((px, py, z_bot))
            liner_verts.append((px, py, z_top))
            roof_verts.append((px, py, z_top))
            px_i = cx + (rad - 0.014) * math.cos(ang)
            py_i = cy + (rad - 0.014) * math.sin(ang)
            px_o = cx + (rad + 0.052) * math.cos(ang)
            py_o = cy + (rad + 0.052) * math.sin(ang)
            zlo_o, _ = _surface_z(bvh_main, px_o, py_o)
            lip_verts.append((px_i, py_i, z_bot - 0.003))
            lip_verts.append((px_o, py_o, zlo_o - 0.003))

        for i in range(n_seg):
            ni = (i + 1) % n_seg
            ang_mid = math.tau * (i + 0.5) / n_seg
            px_m = cx + rad * math.cos(ang_mid)
            py_m = cy + rad * math.sin(ang_mid)
            in_trough_gap = (
                (sign > 0 and px_m > cx + 0.22 and -0.46 < py_m < -0.22)
                or (sign < 0 and px_m < cx - 0.22 and -0.46 < py_m < -0.22)
            )
            a0, a1 = 2 * i, 2 * i + 1
            b0, b1 = 2 * ni, 2 * ni + 1
            if not in_trough_gap:
                # Inward-into-well winding
                liner_faces.append((a0, b0, b1, a1))
                lip_faces.append((a0, b0, b1, a1))

        roof_idx = len(liner_verts)
        liner_verts.append((cx, cy, bay_roof_z))
        liner_verts.extend(roof_verts)
        for i in range(n_seg):
            ni = (i + 1) % n_seg
            # Downward (-Z) normal into bay
            liner_faces.append((roof_idx, roof_idx + 1 + ni, roof_idx + 1 + i))

        well_parts.append(mesh_object(f"WheelWellLiner_{sfx}", liner_verts, liner_faces, exterior, mats["wheel_well"], smooth=True))
        well_parts.append(mesh_object(f"WheelWellRim_{sfx}", lip_verts, lip_faces, exterior, mats["wheel_well_rib"], smooth=False))

        # Outboard leg retract trough (inward-into-trough normals, strictly below upper wing skin!)
        t_x0, t_x1 = sign * 0.76, sign * 1.48
        t_y0_a, t_y0_b = -0.460, -0.220
        corners_2d = [(t_x0, t_y0_a), (t_x1, t_y0_a), (t_x1, t_y0_b), (t_x0, t_y0_b)]
        if sign < 0:
            corners_2d = list(reversed(corners_2d))
        tb_v, tt_v = [], []
        for px, py in corners_2d:
            zlo, zhi = _surface_z(bvh_main, px, py)
            tb_v.append((px, py, zlo - 0.002))
            tt_v.append((px, py, min(zhi - 0.045, zlo + 0.145)))
        t_verts = tb_v + tt_v
        t_faces = [(4, 7, 6, 5), (0, 1, 5, 4), (2, 3, 7, 6)]
        t_faces.append((1, 2, 6, 5) if sign > 0 else (3, 0, 4, 7))
        well_parts.append(mesh_object(f"WheelWellTrough_{sfx}", t_verts, t_faces, exterior, mats["wheel_well"], smooth=False))

        # Structural ribs, hydraulic retract jack & brake line in main well
        for rx_off in (-0.14, 0.0, 0.14):
            rx = cx + sign * rx_off
            half_chord_rib = math.sqrt(max(0.01, (rad - 0.04) ** 2 - rx_off * rx_off))
            zlo_r, zhi_r = _surface_z(bvh_main, rx, cy)
            well_parts.append(box(f"WellRib_{sfx}_{rx_off:+.2f}", (rx, cy, min(zhi_r - 0.06, zlo_r + 0.16)), (0.012, half_chord_rib * 1.75, 0.024), exterior, mats["wheel_well_rib"]))

        j_a = (sign * 0.84, -0.32, _surface_z(bvh_main, sign * 0.84, -0.32)[0] + 0.11)
        j_mid = (sign * 1.14, -0.34, _surface_z(bvh_main, sign * 1.14, -0.34)[0] + 0.10)
        j_b = (sign * 1.42, -0.36, _surface_z(bvh_main, sign * 1.42, -0.36)[0] + 0.085)
        well_parts.append(cylinder_between(f"RetractJackBody_{sfx}", j_a, j_mid, 0.019, exterior, mats["wheel_well_rib"], vertices=10))
        well_parts.append(cylinder_between(f"RetractJackRod_{sfx}", j_mid, j_b, 0.010, exterior, mats["chrome"], vertices=10))
        hyd_pts = [
            (sign * 0.48, -0.44, _surface_z(bvh_main, sign * 0.48, -0.44)[0] + 0.12),
            (sign * 0.88, -0.41, _surface_z(bvh_main, sign * 0.88, -0.41)[0] + 0.11),
            (sign * 1.38, -0.40, _surface_z(bvh_main, sign * 1.38, -0.40)[0] + 0.09),
        ]
        well_parts.append(tube_from_points(f"WellHydLine_{sfx}", hyd_pts, 0.005, exterior, mats["hydraulic_brass"], resolution=1))

    # --- Forward Nose Wheel Bay in FuselageFront (|x| < 0.16, y in [2.42, 3.30]) ---
    fuselage_front.data.calc_loop_triangles()
    nf_verts = [fuselage_front.matrix_world @ v.co for v in fuselage_front.data.vertices]
    nf_tris = [tuple(t.vertices) for t in fuselage_front.data.loop_triangles]
    bvh_nose = BVHTree.FromPolygons(nf_verts, nf_tris, all_triangles=True)

    # Sample flush closed nose-bay twin doors (with crisp 2.5 mm centerline panel groove) BEFORE carving!
    n_xs = [-0.190, -0.125, -0.055, -0.004, 0.0, 0.004, 0.055, 0.125, 0.190]
    n_ys = [2.37 + (3.35 - 2.37) * r / 8.0 for r in range(9)]
    n_grid = [[(px, py) for px in n_xs] for py in n_ys]
    stowed_covers["Tail"] = _make_flush_patch(
        "GearStowedCoverTail", n_grid, bvh_nose, -0.65, exterior, mats["airframe"], seam_col=4,
    )

    def _in_nose_well(x: float, y: float, pad: float = 0.0) -> bool:
        return abs(x) < (0.155 + pad) and (2.42 - pad) < y < (3.30 + pad)

    bm = bmesh.new()
    bm.from_mesh(fuselage_front.data)
    bm.faces.ensure_lookup_table()
    sub_edges = set()
    for f in bm.faces:
        if f.normal.z >= -0.35:
            continue
        ctr = f.calc_center_median()
        if _in_nose_well(ctr.x, ctr.y, pad=0.10):
            for e in f.edges:
                sub_edges.add(e)
    if sub_edges:
        bmesh.ops.subdivide_edges(bm, edges=list(sub_edges), cuts=1, use_grid_fill=True)
        bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.faces.ensure_lookup_table()
    del_faces = [
        f for f in bm.faces
        if f.normal.z < -0.35 and all(_in_nose_well(v.co.x, v.co.y, pad=-0.008) for v in f.verts)
    ]
    if del_faces:
        bmesh.ops.delete(bm, geom=del_faces, context="FACES")
    bm.to_mesh(fuselage_front.data)
    bm.free()
    fuselage_front.data.update()

    nw_corners = [(-0.168, 2.40), (0.168, 2.40), (0.168, 3.32), (-0.168, 3.32)]
    nb_v, nt_v = [], []
    for px, py in nw_corners:
        zlo, _ = _surface_z(bvh_nose, px, py, z_lo_fb=-0.65)
        nb_v.append((px, py, zlo - 0.002))
        nt_v.append((px, py, zlo + 0.26))
    nw_verts = nb_v + nt_v
    # Inward-into-well normals (ceiling faces -Z, walls face into nose bay)
    nw_faces = [(4, 7, 6, 5), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    well_parts.append(mesh_object("NoseWheelWellLiner", nw_verts, nw_faces, exterior, mats["wheel_well"], smooth=False))
    # Nose bay ribs + retract actuator
    for ry in (2.60, 2.86, 3.12):
        zlo_n, _ = _surface_z(bvh_nose, 0.0, ry, z_lo_fb=-0.65)
        well_parts.append(box(f"NoseWellRib_{ry:.2f}", (0.0, ry, zlo_n + 0.26), (0.29, 0.015, 0.032), exterior, mats["wheel_well_rib"]))
    nz_a = _surface_z(bvh_nose, 0.0, 2.55, z_lo_fb=-0.65)[0] + 0.16
    nz_b = _surface_z(bvh_nose, 0.0, 3.15, z_lo_fb=-0.65)[0] + 0.12
    well_parts.append(cylinder_between("NoseRetractActuator", (0.04, 2.55, nz_a), (0.04, 3.15, nz_b), 0.018, exterior, mats["wheel_well_rib"], vertices=10))
    well_parts.append(tube_from_points("NoseWellHydLine", [(-0.08, 2.48, nz_a), (-0.09, 2.88, nz_a - 0.02), (-0.06, 3.22, nz_b)], 0.005, exterior, mats["hydraulic_brass"], resolution=1))

    return well_parts, stowed_covers


def build_jumo004_internals(
    side_sfx: str,
    sign: float,
    intake_center: Vector,
    exhaust_center: Vector,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[bpy.types.Object, list[bpy.types.Object]]:
    """Build detailed 32-blade axial compressor rotor (`PropellerL/R` -> `CompressorL/R`)
    plus full-diameter sealed dark intake throat liner/bulkhead and Jumo 004 exhaust cavity."""
    prop_empty = empty(f"Propeller{side_sfx}", intake_center, exterior)
    comp_parts: list[bpy.types.Object] = []
    # Compressor hub disc + 32 radial pitched axial compressor blades reaching cleanly to throat bore
    comp_parts.append(
        cylinder(f"CompHub_{side_sfx}", intake_center, 0.125, 0.04, exterior, mats["gun_metal"], axis=(0.0, 1.0, 0.0), vertices=24)
    )
    n_blades = 32
    r_in, r_out = 0.115, 0.285
    for k in range(n_blades):
        ang = math.tau * k / n_blades
        ca, sa = math.cos(ang), math.sin(ang)
        tx, tz = -sa, ca
        # Twisted blade quad
        b_verts = [
            (intake_center.x + r_in * ca - 0.006 * tx, intake_center.y + 0.012, intake_center.z + r_in * sa - 0.006 * tz),
            (intake_center.x + r_in * ca + 0.006 * tx, intake_center.y - 0.012, intake_center.z + r_in * sa + 0.006 * tz),
            (intake_center.x + r_out * ca + 0.009 * tx, intake_center.y - 0.010, intake_center.z + r_out * sa + 0.009 * tz),
            (intake_center.x + r_out * ca - 0.009 * tx, intake_center.y + 0.010, intake_center.z + r_out * sa - 0.009 * tz),
        ]
        comp_parts.append(mesh_object(f"CompBlade_{side_sfx}_{k}", b_verts, [(0, 1, 2, 3)], exterior, mats["compressor_blade"], smooth=False))

    comp_mesh = join_meshes(f"Compressor{side_sfx}", comp_parts, exterior)
    comp_mesh.data.transform(Matrix.Translation(-intake_center) @ comp_mesh.matrix_world)
    comp_mesh.matrix_world = Matrix.Translation(intake_center)
    parent_keep(comp_mesh, prop_empty)

    # Full-length watertight dark intake duct sleeve & backing bulkhead running from the
    # front nacelle lip throat (y = cy + 0.300 ~= 1.864, matching inner lip r_min ~= 0.212)
    # continuously back past the 32-blade compressor (cy) to the solid bulkhead (cy - 0.180).
    # Closed-section wall ensures outward-facing outer wall (strictly inside outer nacelle
    # cowling at every station) and INWARD-facing inner duct wall -> 0 oblique sky leaks!
    cx, cy, cz = intake_center.x, intake_center.y, intake_center.z
    liner_prof = [
        # Outer backing wall (front lip throat -> aft bulkhead, strictly inside nacelle r_min)
        (cy + 0.300, 0.235),
        (cy + 0.245, 0.270),
        (cy + 0.180, 0.295),
        (cy + 0.100, 0.318),
        (cy - 0.020, 0.352),
        (cy - 0.180, 0.382),
        # Inner intake duct wall (aft bulkhead -> front lip throat; normals face inward toward axis)
        (cy - 0.180, 0.282),
        (cy - 0.020, 0.282),
        (cy + 0.100, 0.268),
        (cy + 0.180, 0.246),
        (cy + 0.245, 0.224),
        (cy + 0.300, 0.214),
    ]
    n_seg = 32
    n_lp = len(liner_prof)
    lv = [
        (cx + r * math.cos(math.tau * j / n_seg), yy, cz + r * math.sin(math.tau * j / n_seg))
        for yy, r in liner_prof for j in range(n_seg)
    ]
    lf = [
        (i * n_seg + j, ((i + 1) % n_lp) * n_seg + j, ((i + 1) % n_lp) * n_seg + (j + 1) % n_seg, i * n_seg + (j + 1) % n_seg)
        for i in range(n_lp) for j in range(n_seg)
    ]
    liner_obj = mesh_object(f"IntakeDuctLiner_{side_sfx}", lv, lf, exterior, mats["exhaust_bore"], smooth=True)
    fix_winding_per_island(liner_obj, flip_open_radial=False)

    static_hw: list[bpy.types.Object] = [
        liner_obj,
        cylinder(
            f"IntakeThroat_{side_sfx}",
            (cx, cy - 0.18, cz),
            0.382, 0.07, exterior, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=32,
        ),
        cylinder(
            f"ExhaustBore_{side_sfx}",
            (exhaust_center.x, exhaust_center.y + 0.10, exhaust_center.z),
            0.235, 0.14, exterior, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=24,
        ),
    ]
    return prop_empty, static_hw


def build_detailed_tyre_and_hub(
    suffix: str,
    side_sign: float,
    tyre_isls: list[dict],
    z_offset: float,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
    is_nose: bool = False,
) -> tuple[Vector, list[bpy.types.Object], list[bpy.types.Object]]:
    """Build treaded Luftwaffe tyre + pressed alloy dish hub & brake drum."""
    pts = [p for isl in tyre_isls for p in isl["coords"]]
    cx = 0.5 * (min(p.x for p in pts) + max(p.x for p in pts))
    cy = 0.5 * (min(p.y for p in pts) + max(p.y for p in pts))
    cz = 0.5 * (min(p.z for p in pts) + max(p.z for p in pts)) + z_offset
    r_outer = 0.5 * (max(p.z for p in pts) - min(p.z for p in pts))
    half_w = 0.5 * (max(p.x for p in pts) - min(p.x for p in pts))
    r_rim = r_outer * 0.52

    center = Vector((cx, cy, cz))
    tread_g = 0.006 if not is_nose else 0.0045
    prof = [
        (-half_w * 0.72, r_rim, False),
        (-half_w * 0.88, r_rim + 0.014, False),
        (-half_w * 0.99, r_rim + 0.052, False),
        (-half_w * 0.96, r_outer - 0.038, False),
        (-half_w * 0.78, r_outer - 0.010, True),
        (-half_w * 0.56, r_outer - tread_g, True),
        (-half_w * 0.34, r_outer - 0.001, True),
        (-half_w * 0.22, r_outer, True),
        (0.0, r_outer - tread_g, True),
        (half_w * 0.22, r_outer, True),
        (half_w * 0.34, r_outer - 0.001, True),
        (half_w * 0.56, r_outer - tread_g, True),
        (half_w * 0.78, r_outer - 0.010, True),
        (half_w * 0.96, r_outer - 0.038, False),
        (half_w * 0.99, r_rim + 0.052, False),
        (half_w * 0.88, r_rim + 0.014, False),
        (half_w * 0.72, r_rim, False),
    ]
    n_rad = 32 if not is_nose else 28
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
    parts.append(cylinder(f"GearRim_{suffix}", center, r_rim + 0.005, half_w * 1.24, exterior, mats["metal_hub"], axis=(1.0, 0.0, 0.0), vertices=24))
    brake_parts: list[bpy.types.Object] = []

    if is_nose:
        for sx in (-1.0, 1.0):
            hx = center.x + sx * (half_w * 0.62)
            parts.append(cylinder(f"GearHubRecess_{suffix}_{sx:+.0f}", (hx - sx * 0.01, center.y, center.z), r_rim * 0.76, 0.016, exterior, mats["dark"], axis=(1.0, 0.0, 0.0), vertices=18))
            parts.append(cylinder(f"GearAxleCap_{suffix}_{sx:+.0f}", (hx + sx * 0.008, center.y, center.z), 0.036, 0.032, exterior, mats["metal_strut"], axis=(1.0, 0.0, 0.0), vertices=12))
    else:
        # On Me 262 main gear, strut is OUTBOARD of wheel -> visible face is INBOARD (-side_sign)
        inboard_x = center.x - side_sign * (half_w * 0.64)
        outboard_x = center.x + side_sign * (half_w * 0.66)
        parts.append(cylinder(f"GearHubRecess_{suffix}", (inboard_x + side_sign * 0.014, center.y, center.z), r_rim * 0.80, 0.018, exterior, mats["dark"], axis=(1.0, 0.0, 0.0), vertices=20))
        parts.append(cylinder(f"GearAxleCap_{suffix}", (inboard_x - side_sign * 0.006, center.y, center.z), 0.044, 0.036, exterior, mats["metal_strut"], axis=(1.0, 0.0, 0.0), vertices=12))
        for k in range(8):
            ang = math.tau * k / 8.0
            sa_v = Vector((inboard_x - side_sign * 0.002, center.y + 0.038 * math.cos(ang), center.z + 0.038 * math.sin(ang)))
            sb_v = Vector((inboard_x + side_sign * 0.004, center.y + (r_rim * 0.84) * math.cos(ang), center.z + (r_rim * 0.84) * math.sin(ang)))
            parts.append(cylinder_between(f"GearSpoke{k}_{suffix}", sa_v, sb_v, 0.012, exterior, mats["metal_hub"], vertices=8))
        brake_parts.append(cylinder(f"GearBrakeDrum_{suffix}", (outboard_x, center.y, center.z), r_rim * 0.72, 0.044, exterior, mats["dark"], axis=(1.0, 0.0, 0.0), vertices=18))

    return center, parts, brake_parts


def build_main_oleo_hardware(
    suffix: str,
    sign: float,
    wheel_center: Vector,
    z_extend: float,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[list[bpy.types.Object], list[bpy.types.Object]]:
    """Build Me 262 main landing gear strut, drag brace, chrome oleo piston,
    torque scissors, axle stub, and hydraulic brake hose."""
    upper_parts: list[bpy.types.Object] = []
    lower_parts: list[bpy.types.Object] = []

    p_top = Vector((sign * 1.485, -0.37, -0.68))
    p_bot = Vector((sign * 1.455, -0.34, -1.44 - z_extend))
    axis = (p_bot - p_top).normalized()
    length = (p_bot - p_top).length

    def along(t: float) -> Vector:
        return p_top + axis * (t * length)

    aft = Vector((0.0, -1.0, 0.0))
    aft = (aft - axis * aft.dot(axis)).normalized()
    out_dir = Vector((sign, 0.0, 0.0))
    out_dir = (out_dir - axis * out_dir.dot(axis)).normalized()

    upper_parts.append(cylinder_between(f"GearUpperStrut_{suffix}", p_top, along(0.66), 0.048, exterior, mats["metal_strut"], vertices=16))
    upper_parts.append(cylinder_between(f"GearDragBrace_{suffix}", Vector((sign * 1.24, -0.34, -0.66)), along(0.36), 0.022, exterior, mats["metal_strut"], vertices=10))
    upper_parts.append(cylinder_between(f"OleoGlandSeal_{suffix}", along(0.62), along(0.68), 0.052, exterior, mats["dark"], vertices=16))

    lower_parts.append(cylinder_between(f"OleoChromePiston_{suffix}", along(0.56), p_bot, 0.036, exterior, mats["chrome"], vertices=16))
    lower_parts.append(cylinder_between(f"GearAxleStub_{suffix}", p_bot, wheel_center, 0.034, exterior, mats["metal_strut"], vertices=12))

    lug_hi = along(0.58) + aft * 0.046
    knuckle = along(0.76) + aft * 0.130
    lug_lo = along(0.94) + aft * 0.042
    for side_off in (-0.016, 0.016):
        off_v = out_dir * side_off
        upper_parts.append(cylinder_between(f"ScissorUpper_{suffix}_{side_off:+.2f}", lug_hi + off_v, knuckle + off_v, 0.010, exterior, mats["metal_strut"], vertices=8))
        lower_parts.append(cylinder_between(f"ScissorLower_{suffix}_{side_off:+.2f}", knuckle + off_v, lug_lo + off_v, 0.010, exterior, mats["metal_strut"], vertices=8))

    brake_pts = [
        along(0.08) + aft * 0.046,
        along(0.45) + aft * 0.052,
        along(0.74) + aft * 0.095,
        p_bot + Vector((-sign * 0.04, -0.02, 0.02)),
        Vector((wheel_center.x + sign * 0.06, wheel_center.y, wheel_center.z)),
    ]
    upper_parts.append(tube_from_points(f"BrakeHose_{suffix}", brake_pts, 0.006, exterior, mats["dark"], resolution=1))
    lower_parts.append(cylinder_between(f"BrakeUnion_{suffix}", brake_pts[-2], brake_pts[-1], 0.010, exterior, mats["hydraulic_brass"], vertices=8))

    return upper_parts, lower_parts


def build_nose_gear_hardware(
    nose_center: Vector,
    z_extend: float,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[Vector, list[bpy.types.Object]]:
    """Build detailed Me 262 nose gear strut, twin-arm fork, chrome oleo,
    drag brace, torque link, and twin open nose bay doors."""
    p_top = Vector((0.0, 3.22, -0.52))
    p_fork = Vector((0.0, nose_center.y - 0.02, nose_center.z + 0.36))
    parts: list[bpy.types.Object] = [
        cylinder_between("NoseUpperStrut", p_top, p_top.lerp(p_fork, 0.65), 0.042, exterior, mats["metal_strut"], vertices=16),
        cylinder_between("NoseOleoGland", p_top.lerp(p_fork, 0.60), p_top.lerp(p_fork, 0.67), 0.046, exterior, mats["dark"], vertices=16),
        cylinder_between("NoseChromePiston", p_top.lerp(p_fork, 0.56), p_fork, 0.032, exterior, mats["chrome"], vertices=16),
        cylinder_between("NoseDragBrace", (0.0, 2.66, -0.58), p_top.lerp(p_fork, 0.44), 0.022, exterior, mats["metal_strut"], vertices=10),
        cylinder_between("NoseAxleBar", (-0.115, nose_center.y, nose_center.z), (0.115, nose_center.y, nose_center.z), 0.024, exterior, mats["metal_strut"], vertices=12),
        # Twin fork yokes
        cylinder_between("NoseForkBridge", (-0.11, p_fork.y, p_fork.z), (0.11, p_fork.y, p_fork.z), 0.024, exterior, mats["metal_strut"], vertices=12),
        cylinder_between("NoseForkL", (-0.105, p_fork.y, p_fork.z), (-0.105, nose_center.y, nose_center.z), 0.020, exterior, mats["metal_strut"], vertices=10),
        cylinder_between("NoseForkR", (0.105, p_fork.y, p_fork.z), (0.105, nose_center.y, nose_center.z), 0.020, exterior, mats["metal_strut"], vertices=10),
        # Aft steering torque scissors
        cylinder_between("NoseScissorHi", (0.0, p_top.lerp(p_fork, 0.55).y - 0.04, p_top.lerp(p_fork, 0.55).z), (0.0, p_fork.y - 0.14, p_fork.z + 0.10), 0.009, exterior, mats["metal_strut"], vertices=8),
        cylinder_between("NoseScissorLo", (0.0, p_fork.y - 0.14, p_fork.z + 0.10), (0.0, p_fork.y - 0.03, p_fork.z + 0.02), 0.009, exterior, mats["metal_strut"], vertices=8),
    ]
    # Twin contoured, tapered nose-wheel bay doors following the Me 262 lower nose chine
    for sx, sfx in ((-1.0, "L"), (1.0, "R")):
        d_rings = []
        for yy, z_hi, z_lo, x_hi, x_mid, x_lo in (
            (2.44, -0.625, -0.805, 0.165, 0.184, 0.194),
            (2.70, -0.600, -0.780, 0.165, 0.184, 0.194),
            (3.00, -0.560, -0.735, 0.160, 0.178, 0.186),
            (3.26, -0.510, -0.655, 0.145, 0.158, 0.162),
        ):
            th = 0.011
            z_mid = 0.5 * (z_hi + z_lo)
            ring = [
                (sx * x_hi, yy, z_hi),
                (sx * x_mid, yy, z_mid),
                (sx * x_lo, yy, z_lo),
                (sx * (x_lo - th), yy, z_lo),
                (sx * (x_mid - th), yy, z_mid),
                (sx * (x_hi - th), yy, z_hi),
            ]
            d_rings.append(ring if sx > 0 else list(reversed(ring)))
        # Build closed contoured loft for NoseGearDoor
        n_r = len(d_rings)
        n_c = len(d_rings[0])
        dv = [p for r in d_rings for p in r]
        df = [
            (i * n_c + j, i * n_c + (j + 1) % n_c, (i + 1) * n_c + (j + 1) % n_c, (i + 1) * n_c + j)
            for i in range(n_r - 1) for j in range(n_c)
        ]
        df.append(tuple(range(n_c - 1, -1, -1)))
        df.append(tuple((n_r - 1) * n_c + j for j in range(n_c)))
        door = mesh_object(f"NoseGearDoor_{sfx}", dv, df, exterior, mats["airframe"], smooth=True)
        fix_winding_per_island(door)
        parts.append(door)
        # Inner RLM 02 door stiffener rib & hinge link
        parts.append(box(
            f"NoseGearDoorRib_{sfx}",
            (sx * 0.168, 2.84, -0.69),
            (0.008, 0.64, 0.11),
            exterior,
            mats["wheel_well_rib"],
            rotation=(0.0, sx * 0.12, 0.0),
        ))
    return p_top, parts


# ---------------------------------------------------------------------------
# Main build pipeline
# ---------------------------------------------------------------------------


def main() -> None:
    fast = os.environ.get("AIRCRAFT_FAST", "0") == "1"
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    mgg8_glb = os.path.join(
        root, "art", "reference-models", "me262-a2a-mgg8", "messerschmitt_me_262_a-2a.glb"
    )
    model_dir = os.path.join(root, "game", "assets", "aircraft", ID, "model")
    source_dir = os.path.join(root, "art", "aircraft", ID)
    texture_dir = os.path.join(model_dir, "textures")
    os.makedirs(texture_dir, exist_ok=True)
    os.makedirs(source_dir, exist_ok=True)

    # 1. Import mgg8 CC0 source mesh into a fresh scene and align to Iron Skies frame.
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=mgg8_glb)

    m_rot = Matrix.Rotation(math.pi, 4, "Z")
    for obj in list(bpy.context.scene.objects):
        if obj.type == "MESH":
            obj.data.transform(m_rot @ obj.matrix_world)
            obj.matrix_world = Matrix.Identity(4)

    raw_ny = max(
        v.co.y for o in bpy.context.scene.objects if o.type == "MESH" for v in o.data.vertices
    )
    shift = Vector((0.0, NOSE_Y - raw_ny, Z_SHIFT))
    m_shift = Matrix.Translation(shift)
    for obj in list(bpy.context.scene.objects):
        if obj.type == "MESH":
            obj.data.transform(m_shift)

    # Join the 3 paint-split airframe meshes (Object_4, Object_5, Object_11)
    bpy.ops.object.select_all(action="DESELECT")
    for n in ("Object_4", "Object_5", "Object_11"):
        bpy.data.objects[n].select_set(True)
    bpy.context.view_layer.objects.active = bpy.data.objects["Object_4"]
    bpy.ops.object.join()
    airframe_src = bpy.context.view_layer.objects.active

    # Join the 3 paint-split nacelle meshes (Object_13, Object_14, Object_15)
    bpy.ops.object.select_all(action="DESELECT")
    for n in ("Object_13", "Object_14", "Object_15"):
        bpy.data.objects[n].select_set(True)
    bpy.context.view_layer.objects.active = bpy.data.objects["Object_13"]
    bpy.ops.object.join()
    nacelle_src = bpy.context.view_layer.objects.active

    air_islands = extract_islands(airframe_src, weld_dist=0.0002)
    nac_islands = extract_islands(nacelle_src, weld_dist=0.0002)
    hw_islands = extract_islands(bpy.data.objects["Object_9"], weld_dist=0.0002, palette_name="Image_5")
    glass_islands = extract_islands(bpy.data.objects["Object_7"], weld_dist=0.0002)
    nav_green_isl = extract_islands(bpy.data.objects["Object_17"], weld_dist=0.0002)
    nav_red_isl = extract_islands(bpy.data.objects["Object_19"], weld_dist=0.0002)
    nav_tail_isl = extract_islands(bpy.data.objects["Object_21"], weld_dist=0.0002)

    air_grp = classify_airframe(air_islands)
    hw_grp = classify_hardware(hw_islands)

    print(
        f"[me262] mgg8 islands: airframe={len(air_islands)}, nacelles={len(nac_islands)}, "
        f"hardware={len(hw_islands)} (dropped decals={len(hw_grp['drop_decals'])})"
    )

    # 2. Rebuild cleanly into Iron Skies collections & contract nodes.
    reset_scene()
    exterior = new_collection("EXTERIOR")
    cockpit = new_collection("COCKPIT")
    mats = create_materials(texture_dir)

    # --- Fuselage (decimate intact hull first, then bisect seamlessly) ---
    fuse_raw = make_mesh_from_islands(
        "FuselageIntact",
        air_grp["fuselage"],
        exterior,
        mats["airframe"],
        decimate_ratio=0.18,
        split_angle_deg=180.0,
    )
    fuselage_front, fuselage_center, fuselage_rear = slice_fuselage(
        fuse_raw, FUSELAGE_CUT_FRONT_Y, FUSELAGE_CUT_REAR_Y, exterior, mats["airframe"]
    )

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

    def build_hinged_surface(name: str, isls: list[dict], decimate: float):
        all_pts = [p for isl in isls for p in isl["coords"]]
        pivot = fit_leading_edge_pivot(all_pts)
        return make_mesh_from_islands(
            name, isls, exterior, mats["airframe"], pivot=pivot, decimate_ratio=decimate,
            split_angle_deg=28.0, clean_manifold=True,
        )

    build_hinged_surface("FlapL", air_grp["flap_l"], 0.18)
    build_hinged_surface("FlapR", air_grp["flap_r"], 0.18)
    build_hinged_surface("AileronL", air_grp["aileron_l"], 0.16)
    build_hinged_surface("AileronR", air_grp["aileron_r"], 0.16)
    build_hinged_surface("ElevatorL", air_grp["elevator_l"], 0.18)
    build_hinged_surface("ElevatorR", air_grp["elevator_r"], 0.18)

    rudder_pts = [p for isl in air_grp["rudder"] for p in isl["coords"]]
    rudder_hinge_y = max(p.y for p in rudder_pts) - 0.04
    rudder_hinge_z = 0.5 * (min(p.z for p in rudder_pts) + max(p.z for p in rudder_pts))
    make_mesh_from_islands(
        "Rudder", air_grp["rudder"], exterior, mats["airframe"],
        pivot=Vector((0.0, rudder_hinge_y, rudder_hinge_z)),
        decimate_ratio=0.18, split_angle_deg=30.0, clean_manifold=True,
    )

    # --- Wing + Carved Main & Nose Wheel Wells + Flush Stowed Bay Covers + Nacelles + Tail ---
    wing_obj = make_mesh_from_islands(
        "Wing", air_grp["wings"], exterior, mats["airframe"], decimate_ratio=0.21, split_angle_deg=28.0
    )
    well_hw_parts, stowed_covers = carve_and_build_wheel_wells(fuselage_front, fuselage_center, wing_obj, mats, exterior)

    nac_l = make_mesh_from_islands(
        "NacelleL", [isl for isl in nac_islands if isl["ctr"].x < 0.0], exterior, mats["airframe"],
        decimate_ratio=0.21, split_angle_deg=34.0,
    )
    nac_r = make_mesh_from_islands(
        "NacelleR", [isl for isl in nac_islands if isl["ctr"].x >= 0.0], exterior, mats["airframe"],
        decimate_ratio=0.21, split_angle_deg=34.0,
    )
    static_painted = [
        wing_obj,
        nac_l,
        nac_r,
        make_mesh_from_islands("Fin", air_grp["fin"], exterior, mats["airframe"], decimate_ratio=0.22, split_angle_deg=32.0),
        make_mesh_from_islands("Tailplane", air_grp["tailplane"], exterior, mats["airframe"], decimate_ratio=0.16, split_angle_deg=28.0),
    ]
    join_meshes("ExteriorStatic", static_painted, exterior)

    # --- Static unpainted exterior hardware + Jumo 004B internals + 4x MK 108 cannons ---
    hardware_parts = list(well_hw_parts)

    # 4x MK 108 cannon ports + recessed 30 mm blast tubes + 4 ventral shell-ejection chutes
    if hw_grp["mk108_ports"]:
        hardware_parts.append(make_mesh_from_islands("MK108Ports", hw_grp["mk108_ports"], exterior, mats["exhaust_bore"], split_angle_deg=60.0))
    for k, isl in enumerate(hw_grp["mk108_ports"]):
        # Place crisp gun-metal 30 mm MK 108 muzzle barrel just inside each port
        ctr = isl["ctr"]
        sx = -1.0 if ctr.x < 0 else 1.0
        p_muzzle = Vector((ctr.x - sx * 0.010, ctr.y + 0.015, ctr.z))
        p_breech = Vector((ctr.x - sx * 0.140, ctr.y - 0.350, ctr.z))
        hardware_parts.append(cylinder_between(f"MK108Muzzle{k}", p_breech, p_muzzle, 0.021, exterior, mats["gun_metal"], vertices=12))
    for k, (ex_x, ex_y) in enumerate(((-0.20, 2.15), (-0.11, 2.30), (0.11, 2.30), (0.20, 2.15))):
        hardware_parts.append(box(f"EjectionChute{k}", (ex_x, ex_y, -0.745), (0.050, 0.14, 0.016), exterior, mats["exhaust_bore"]))

    if hw_grp["nose_louvers"]:
        hardware_parts.append(make_mesh_from_islands("NoseLouvers", hw_grp["nose_louvers"], exterior, mats["dark"], split_angle_deg=42.0))
    # Replace self-intersecting negative-volume donor ExhaustShroud with clean closed thick-walled
    # annular Jumo 004B exhaust shrouds (outer wall outward, rolled exit lip, inner bore inward,
    # closed watertight positive-volume torus topology -> 0 inverted shells & 0 REAR backfaces!).
    for sfx, sign in (("L", -1.0), ("R", 1.0)):
        cx_s, cz_s = sign * 2.220, -0.896
        # Closed annular profile (y, r) looped back to start: outer wall aft -> rolled lip -> inner bore fwd -> concealed front bridge
        shroud_prof = [
            (-1.62, 0.275),
            (-1.82, 0.270),
            (-1.92, 0.256),
            (-1.98, 0.244),
            (-2.012, 0.236),
            (-2.018, 0.228),
            (-2.008, 0.220),
            (-1.92, 0.224),
            (-1.76, 0.230),
            (-1.62, 0.234),
        ]
        n_seg = 32
        n_p = len(shroud_prof)
        s_verts = []
        for y_s, r_s in shroud_prof:
            for j in range(n_seg):
                th = math.tau * j / n_seg
                s_verts.append((cx_s + r_s * math.cos(th), y_s, cz_s + r_s * math.sin(th)))
        s_faces = []
        for i in range(n_p):
            ni = (i + 1) % n_p
            for j in range(n_seg):
                nj = (j + 1) % n_seg
                s_faces.append((i * n_seg + j, ni * n_seg + j, ni * n_seg + nj, i * n_seg + nj))
        shroud_obj = mesh_object(f"ExhaustShroud{sfx}", s_verts, s_faces, exterior, mats["hot_steel"], smooth=True, split_angle_deg=42.0)
        fix_winding_per_island(shroud_obj, flip_open_radial=False)
        hardware_parts.append(shroud_obj)
    if hw_grp["exhaust_bullet"]:
        hardware_parts.append(make_mesh_from_islands("NozzleBullet", hw_grp["exhaust_bullet"], exterior, mats["hot_steel"], split_angle_deg=42.0))
    if hw_grp["riedel_bullet"]:
        hardware_parts.append(make_mesh_from_islands("RiedelBullet", hw_grp["riedel_bullet"], exterior, mats["gun_metal"], split_angle_deg=42.0))
    if hw_grp["intake_struts"]:
        hardware_parts.append(make_mesh_from_islands("IntakeStruts", hw_grp["intake_struts"], exterior, mats["metal_strut"], split_angle_deg=42.0))
    if hw_grp["pitot_and_aerial"]:
        hardware_parts.append(make_mesh_from_islands("PitotAerial", hw_grp["pitot_and_aerial"], exterior, mats["gun_metal"], split_angle_deg=42.0))
    if nav_green_isl:
        hardware_parts.append(make_mesh_from_islands("NavGreen", nav_green_isl, exterior, mats["starboard_lens"], split_angle_deg=60.0))
    if nav_red_isl:
        hardware_parts.append(make_mesh_from_islands("NavRed", nav_red_isl, exterior, mats["port_lens"], split_angle_deg=60.0))
    if nav_tail_isl:
        hardware_parts.append(make_mesh_from_islands("NavTail", nav_tail_isl, exterior, mats["tail_lens"], split_angle_deg=60.0))

    # Jumo 004B compressor rotors (PropellerL / PropellerR) & intake/exhaust cavities
    for sfx, sign in (("L", -1.0), ("R", 1.0)):
        in_isls = [i for i in hw_grp["intake_cone"] if (i["ctr"].x < 0) == (sign < 0)]
        ex_isls = [i for i in hw_grp["exhaust_bullet"] if (i["ctr"].x < 0) == (sign < 0)]
        in_ctr = in_isls[0]["ctr"] if in_isls else Vector((sign * 2.22, 1.56, -0.77))
        ex_ctr = ex_isls[0]["ctr"] if ex_isls else Vector((sign * 2.22, -1.79, -0.88))
        _, nac_hw = build_jumo004_internals(sfx, sign, in_ctr, ex_ctr, mats, exterior)
        hardware_parts.extend(nac_hw)

    if hardware_parts:
        join_meshes("ExteriorHardware", hardware_parts, exterior)

    # --- Clear Canopy Glazing (`Canopy` fixed windscreen/rear + `CanopyHood` opening hood) ---
    main_glass_isls = [isl for isl in glass_islands if isl["n_faces"] > 50]
    inner_sight_glass = [isl for isl in glass_islands if isl["n_faces"] <= 50]

    raw_glass = make_mesh_from_islands(
        "CanopyGlassIntact", main_glass_isls, exterior, mats["glass"], decimate_ratio=0.70, split_angle_deg=180.0
    )
    wind_glass = _bisect_segment(raw_glass, None, "CanopyWindscreenGlass", CANOPY_WIND_SPLIT_Y, None, exterior, mats["glass"])
    rear_glass = _bisect_segment(raw_glass, None, "CanopyRearGlass", None, CANOPY_REAR_SPLIT_Y, exterior, mats["glass"])
    canopy_fixed = join_meshes("Canopy", [wind_glass, rear_glass], exterior)

    hood_glass_obj = _bisect_segment(
        raw_glass, None, "CanopyHoodGlass", CANOPY_REAR_SPLIT_Y, CANOPY_WIND_SPLIT_Y, exterior, mats["glass"]
    )
    bpy.data.objects.remove(raw_glass, do_unlink=True)

    canopy_hood_empty = empty("CanopyHood", (0.0, 0.0, 0.0), exterior)
    parent_keep(canopy_hood_empty, canopy_fixed)
    parent_keep(hood_glass_obj, canopy_hood_empty)

    # Split canopy side rails cleanly at hood split planes (do NOT EdgeSplit before bisecting!)
    hood_frame_parts = []
    fixed_frame_parts = []
    if hw_grp["canopy_rails"]:
        rails_raw = make_mesh_from_islands("CanopyRailsIntact", hw_grp["canopy_rails"], exterior, mats["airframe"], split_angle_deg=180.0)
        fixed_frame_parts.append(_bisect_segment(rails_raw, None, "RailWind", CANOPY_WIND_SPLIT_Y, None, exterior, mats["airframe"]))
        fixed_frame_parts.append(_bisect_segment(rails_raw, None, "RailRear", None, CANOPY_REAR_SPLIT_Y, exterior, mats["airframe"]))
        hood_frame_parts.append(_bisect_segment(rails_raw, None, "RailHood", CANOPY_REAR_SPLIT_Y, CANOPY_WIND_SPLIT_Y, exterior, mats["airframe"]))
        bpy.data.objects.remove(rails_raw, do_unlink=True)

    if hw_grp["canopy_hood_bow"]:
        hood_frame_parts.append(make_mesh_from_islands("HoodRearBow", hw_grp["canopy_hood_bow"], exterior, mats["airframe"], split_angle_deg=180.0))
    if hood_frame_parts:
        hood_frame_obj = join_meshes("CanopyHoodFrame", hood_frame_parts, exterior)
        fix_winding_per_island(hood_frame_obj, flip_open_radial=True)
        parent_keep(hood_frame_obj, canopy_hood_empty)

    if hw_grp["canopy_wind_bow"]:
        fixed_frame_parts.append(make_mesh_from_islands("WindscreenBow", hw_grp["canopy_wind_bow"], exterior, mats["airframe"], split_angle_deg=180.0))
    if hw_grp["canopy_fixed_frames"]:
        fixed_frame_parts.append(make_mesh_from_islands("CanopyFixedFrames", hw_grp["canopy_fixed_frames"], exterior, mats["airframe"], split_angle_deg=180.0))
    if inner_sight_glass:
        fixed_frame_parts.append(make_mesh_from_islands("ExtSightGlass", inner_sight_glass, exterior, mats["glass"], split_angle_deg=180.0))
    if hw_grp["cockpit_liner"]:
        liner_obj = make_mesh_from_islands("ExtCockpitLiner", hw_grp["cockpit_liner"], exterior, mats["interior"], decimate_ratio=0.65, split_angle_deg=180.0)
        # Strip boxy wheel-well portion below z=-0.25 so carved wheel bays stay unobstructed
        bm_l = bmesh.new()
        bm_l.from_mesh(liner_obj.data)
        drop_l = [f for f in bm_l.faces if f.calc_center_median().z < -0.25]
        if drop_l:
            bmesh.ops.delete(bm_l, geom=drop_l, context="FACES")
        _fix_winding_bm(bm_l)
        bm_l.to_mesh(liner_obj.data)
        bm_l.free()
        fixed_frame_parts.append(liner_obj)
    if hw_grp["cockpit_interior_ext"]:
        fixed_frame_parts.append(make_mesh_from_islands("ExtCockpitTub", hw_grp["cockpit_interior_ext"], exterior, mats["interior"], decimate_ratio=0.75, split_angle_deg=180.0))
    if hw_grp["cockpit_dark"]:
        fixed_frame_parts.append(make_mesh_from_islands("ExtCockpitDark", hw_grp["cockpit_dark"], exterior, mats["cockpit_dark"], split_angle_deg=180.0))
    if hw_grp["cockpit_dials"]:
        fixed_frame_parts.append(make_mesh_from_islands("ExtCockpitDials", hw_grp["cockpit_dials"], exterior, mats["gauge_face"], split_angle_deg=180.0))
    # Opaque light-blocker floor beneath exterior cockpit tub (z = -0.34, strictly below hero cockpit
    # floor z=-0.20 and above main wheel bay ceiling z~-0.58) so zero sunlight leaks onto ground shadow!
    fixed_frame_parts.append(box("ExtCockpitBellySeal", (0.0, -0.30, -0.34), (0.86, 1.62, 0.04), exterior, mats["cockpit_dark"]))
    # Contour fixed rear teardrop glazing & FuselageRear dorsal turtledeck (y in [-2.55, -0.98])
    # smoothly onto the measured Me 262 A-1a side profile (PD USAAF F-SU-1111-ND Fig. 8 & CC0 profile):
    # lowers the stretched rear glass by 5-12 cm and removes mgg8's 9 cm vertical fairing cliff at y=-2.30..-2.35
    # while staying C0/C1-continuous at y=-0.98 (hood split), y=-2.55 (rear spine), and z<=0.355 (cockpit sill).
    _rear_profile = (
        (-2.55, 0.397, 0.397),
        (-2.50, 0.402, 0.398),
        (-2.35, 0.418, 0.402),
        (-2.30, 0.503, 0.404),
        (-2.20, 0.515, 0.410),
        (-2.00, 0.555, 0.435),
        (-1.70, 0.616, 0.540),
        (-1.40, 0.690, 0.640),
        (-1.10, 0.757, 0.742),
        (-0.98, 0.783, 0.783),
    )

    def _rear_top_scale(yv: float) -> float:
        if yv <= -2.55 or yv >= -0.98:
            return 1.0
        for idx in range(len(_rear_profile) - 1):
            y0, c0, t0 = _rear_profile[idx]
            y1, c1, t1 = _rear_profile[idx + 1]
            if y0 <= yv <= y1:
                u = (yv - y0) / (y1 - y0)
                cur = c0 + (c1 - c0) * u
                tgt = t0 + (t1 - t0) * u
                z_sill = 0.355
                return min(1.0, max(0.0, (tgt - z_sill) / max(0.02, cur - z_sill)))
        return 1.0

    def _contour_rear_canopy_and_spine(obj: bpy.types.Object | None) -> None:
        if obj is None or obj.type != "MESH":
            return
        z_sill = 0.355
        changed = False
        for v in obj.data.vertices:
            yv = v.co.y
            if -2.55 < yv < -0.98 and v.co.z > z_sill:
                sc = _rear_top_scale(yv)
                if sc < 0.9999:
                    v.co.z = z_sill + (v.co.z - z_sill) * sc
                    changed = True
        if changed:
            obj.data.update()

    _contour_rear_canopy_and_spine(fuselage_rear)
    _contour_rear_canopy_and_spine(canopy_fixed)
    if fixed_frame_parts:
        legacy_obj = join_meshes("CanopyFrameLegacy", fixed_frame_parts, exterior)
        _contour_rear_canopy_and_spine(legacy_obj)
        fix_winding_per_island(legacy_obj, flip_open_radial=False)

    # --- Tricycle Landing Gear: GearMainL/R (inward retract + oleo + wheel) & GearTail (nose gear) ---
    for side, suffix, sign in (("l", "L", -1.0), ("r", "R", 1.0)):
        pivot = Vector((sign * 1.485, -0.37, -0.68))
        gear_empty = empty(f"GearMain{suffix}", pivot, exterior)

        wheel_center, wheel_spin_parts, brake_parts = build_detailed_tyre_and_hub(
            suffix, sign, hw_grp[f"gear_main_{side}_tyre"], -MAIN_GEAR_STATIC_EXTEND_M, mats, exterior, is_nose=False
        )
        oleo_upper, oleo_lower = build_main_oleo_hardware(
            suffix, sign, wheel_center, MAIN_GEAR_STATIC_EXTEND_M, mats, exterior
        )

        upper_parts = list(oleo_upper)
        if hw_grp[f"gear_main_{side}_door"]:
            door_obj = make_mesh_from_islands(
                f"GearDoor{suffix}", hw_grp[f"gear_main_{side}_door"], exterior, mats["airframe"],
                split_angle_deg=42.0,
            )
            upper_parts.append(door_obj)

        assembly = join_meshes(f"GearAssembly{suffix}", upper_parts, exterior)
        bpy.context.view_layer.update()
        assembly.data.transform(Matrix.Translation(-pivot) @ assembly.matrix_world)
        assembly.matrix_world = Matrix.Translation(pivot)
        parent_keep(assembly, gear_empty)

        oleo_empty = empty(f"GearOleo{suffix}", wheel_center, exterior)
        parent_keep(oleo_empty, gear_empty)
        oleo_piston = join_meshes(f"GearOleoPiston{suffix}", oleo_lower + brake_parts, exterior)
        bpy.context.view_layer.update()
        oleo_piston.data.transform(Matrix.Translation(-wheel_center) @ oleo_piston.matrix_world)
        oleo_piston.matrix_world = Matrix.Translation(wheel_center)
        parent_keep(oleo_piston, oleo_empty)

        wheel_empty = empty(f"GearWheel{suffix}", wheel_center, exterior)
        parent_keep(wheel_empty, oleo_empty)
        wheel_mesh = join_meshes(f"GearTyreHub{suffix}", wheel_spin_parts, exterior)
        bpy.context.view_layer.update()
        wheel_mesh.data.transform(Matrix.Translation(-wheel_center) @ wheel_mesh.matrix_world)
        wheel_mesh.matrix_world = Matrix.Translation(wheel_center)
        parent_keep(wheel_mesh, wheel_empty)

        # Flush closed bay cover (`GearStowedL/R`) toggled visible in flight when gear retracts
        stowed_empty = empty(f"GearStowed{suffix}", pivot, exterior)
        stowed_mesh = stowed_covers[suffix]
        bpy.context.view_layer.update()
        stowed_mesh.data.transform(Matrix.Translation(-pivot) @ stowed_mesh.matrix_world)
        stowed_mesh.matrix_world = Matrix.Translation(pivot)
        parent_keep(stowed_mesh, stowed_empty)

    # Nose gear (contract node name: GearTail -> GearAssemblyTail + GearWheelTail -> GearTyreHubTail)
    nose_wheel_center, nose_wheel_parts, _ = build_detailed_tyre_and_hub(
        "Tail", 1.0, hw_grp["gear_nose_tyre"], -NOSE_GEAR_STATIC_EXTEND_M, mats, exterior, is_nose=True
    )
    nose_pivot, nose_hw_parts = build_nose_gear_hardware(
        nose_wheel_center, NOSE_GEAR_STATIC_EXTEND_M, mats, exterior
    )
    nose_empty = empty("GearTail", nose_pivot, exterior)
    nose_assembly = join_meshes("GearAssemblyTail", nose_hw_parts, exterior)
    bpy.context.view_layer.update()
    nose_assembly.data.transform(Matrix.Translation(-nose_pivot) @ nose_assembly.matrix_world)
    nose_assembly.matrix_world = Matrix.Translation(nose_pivot)
    parent_keep(nose_assembly, nose_empty)

    nose_wheel_empty = empty("GearWheelTail", nose_wheel_center, exterior)
    parent_keep(nose_wheel_empty, nose_empty)
    nose_wheel_mesh = join_meshes("GearTyreHubTail", nose_wheel_parts, exterior)
    bpy.context.view_layer.update()
    nose_wheel_mesh.data.transform(Matrix.Translation(-nose_wheel_center) @ nose_wheel_mesh.matrix_world)
    nose_wheel_mesh.matrix_world = Matrix.Translation(nose_wheel_center)
    parent_keep(nose_wheel_mesh, nose_wheel_empty)

    # Flush closed twin nose-bay doors (`GearStowedTail`) toggled visible in flight
    stowed_tail_empty = empty("GearStowedTail", nose_pivot, exterior)
    stowed_tail_mesh = stowed_covers["Tail"]
    bpy.context.view_layer.update()
    stowed_tail_mesh.data.transform(Matrix.Translation(-nose_pivot) @ stowed_tail_mesh.matrix_world)
    stowed_tail_mesh.matrix_world = Matrix.Translation(nose_pivot)
    parent_keep(stowed_tail_mesh, stowed_tail_empty)

    # --- Legacy fallback cockpit + DamageSmokeAnchor ---
    build_legacy_cockpit_fallback(cockpit, mats)
    empty("DamageSmokeAnchor", (0.0, -3.75, 0.20), exterior)

    # 3. Shared 4K UV atlas for every airframe-painted mesh + standard UVs for hardware.
    painted = textured_objects(collection_objects(exterior), "airframe")
    atlas_unwrap(painted, margin=0.0022)
    others = [
        obj for obj in collection_objects(exterior) + collection_objects(cockpit)
        if obj.type == "MESH" and obj not in painted
    ]
    uv_unwrap_all(others)

    # 4. Bake 2K world-space AO + 4K geometry buffers, then synthesize 4K photoreal PBR maps!
    ao_path = os.path.join(texture_dir, "me262_camo_ao.png")
    if not fast:
        cache_dir = os.path.expanduser("~/.cache/iron-skies/agy-me262/skin_bake")
        os.makedirs(cache_dir, exist_ok=True)
        bake_atlas_ao(painted, ao_path, size=2048)
        import shutil
        shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))

        bake_geometry_buffers(painted, cache_dir, size=4096)

        subprocess.run(
            [
                "python3",
                os.path.join(os.path.dirname(__file__), "build_me262_skin.py"),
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

    # 5. Scene metadata, save .blend, and export LOD0 GLB.
    scene = bpy.context.scene
    scene["aircraft_id"] = ID
    scene["display_name"] = "Messerschmitt Me 262 A-1a"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG"
    scene["model_variant"] = 'Me 262 A-1a (W.Nr. 500071 "White 3", 9./JG 7, April 1945, CC0 mgg8 base)'

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = os.path.join(source_dir, f"{ID}.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)

    glb_path = os.path.join(model_dir, f"{ID}_lod0.glb")
    objects = collection_objects(exterior) + collection_objects(cockpit)
    export_glb(glb_path, objects)

    total_tris = 0
    for obj in objects:
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            total_tris += len(obj.data.loop_triangles)
    print(f"Wrote {glb_path} ({total_tris} tris)")
    print(f"Wrote {blend_path}")


def bake_geometry_buffers(objects: list[bpy.types.Object], out_dir: str, size: int = 4096) -> None:
    """Bake 4K UV-space world Position, Normal, and PartTag buffers via Cycles EMIT."""
    import numpy as np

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

        bm = bmesh.new()
        bm.from_mesh(copy.data)
        drop = [f for f in bm.faces if f.material_index not in airframe_slots]
        if drop:
            bmesh.ops.delete(bm, geom=drop, context="FACES")
        bm.to_mesh(copy.data)
        bm.free()

        # Tags: 0=fuselage, 1=wing/fillet, 2=tailplane/fin, 3=nacelles,
        #       4=canopy_frame, 5=control_surfaces, 6=gear_door
        name = obj.name
        if name.startswith("Fuselage") or name == "GearStowedCoverTail":
            base_tag = 0
        elif name.startswith("GearStowedCover"):
            base_tag = 1
        elif name in ("Rudder", "ElevatorL", "ElevatorR", "FlapL", "FlapR", "AileronL", "AileronR"):
            base_tag = 5
        elif name.startswith(("Canopy", "Rail", "Windscreen", "Hood")):
            base_tag = 4
        elif name.startswith("Gear") or name.startswith("NoseGearDoor"):
            base_tag = 6
        else:
            base_tag = 1

        col_attr = copy.data.color_attributes.new(name="part_tag", type="FLOAT_COLOR", domain="CORNER")
        mw = copy.matrix_world
        for poly in copy.data.polygons:
            ctr = mw @ poly.center
            t = base_tag
            if base_tag == 1:
                if ctr.y < -4.2:
                    t = 2
                elif 1.75 < abs(ctr.x) < 2.68 and ctr.z < -0.35:
                    t = 3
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
        print(f"[me262] baked {out_npy} ({arr.shape})")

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

    for o, prev in hidden_state:
        o.hide_render = prev
    bpy.data.objects.remove(proxy, do_unlink=True)
    scene.render.engine = prev_engine


if __name__ == "__main__":
    main()
