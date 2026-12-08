"""Build the photoreal Focke-Wulf Fw 190 A-8 exterior from the CC0 mgg8 base mesh.

Reproducible pipeline:
  1. Imports the CC0 1.0 Fw 190 A-8/R6 mesh by `mgg8`
     (`art/reference-models/fw190-a8r6-mgg8/focke-wulf_fw_190_a-8r6.glb`).
  2. Transforms from its three-point ground stance (-Y nose, +11.84 deg pitch)
     into the Iron Skies Blender frame (+Y nose, +X starboard, +Z up, origin at CoG).
  3. Strips all old 3D marking/swastika decal geometry (~19.7k faces), separates
     every moving control surface, landing gear assembly, 3-blade VDM propeller,
     12-blade BMW 801 cooling fan, and sliding blown canopy hood into contract
     nodes with exact 3D hinge/strut pivots, bisects the fuselage cleanly into
     FuselageFront / FuselageCenter / FuselageRear and Fin / Rudder with seamless
     transferred normals, carves recessed RLM 02 inward-retracting main wheel wells
     into the lower wing, and applies curvature-preserving decimation to hit the
     LOD0 budget (~54k tris).
  4. Packs all painted airframe surfaces into a single 4K UV atlas, bakes
     world-space AO and 4K world geometry buffers, and synthesises 4K photoreal
     PBR albedo / normal / ORM / AO maps (III./JG 2 White 4, Normandy June 1944,
     RLM 74/75/76 with multi-density fuselage mottle, RLM 70 spinner with white
     spiral, pure-vector Balkenkreuz + tactical codes + W.Nr. + stencils, BMW 801
     exhaust/oil staining, flush rivets, panel seams, and stressed-skin
     oil-canning) via `build_fw190_skin.py`.

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_fw190.py

Fast geometry-only test (skips 4K texture bakes):
    AIRCRAFT_FAST=1 flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_fw190.py

Outputs:
    game/assets/aircraft/fw190-a8/model/fw190-a8_lod0.glb
    art/aircraft/fw190-a8/fw190-a8.blend
"""

from __future__ import annotations

import math
import os
import subprocess
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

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

SPAN = 10.51
SPAN_HALF = SPAN / 2.0
LENGTH = 9.00

# mgg8 Fw 190 A-8/R6 orientation parameters (measured directly on raw GLB):
# Raw GLB faces -Y pitched nose-up 11.84 deg in three-point ground attitude.
MGG8_PITCH_DEG = 11.84
# Model frame placement: spinner tip at +3.85 m, thrust line at -0.02 m places
# the blown canopy crown at +0.994 m directly over the fixed pilot eye
# (0, -0.05, 0.72) and aligned with fw190-a8_cockpit.glb (HoodPane max Z=0.972).
NOSE_Y = 3.85
THRUST_Z = -0.02
# Static oleo squat (m) applied to the lower wheel/axle/oleo piston assembly
# so the 3-point stance sits cleanly on the runway tarmac under aircraft.json
# spring equilibrium without touching aircraft.json.
MAIN_GEAR_STATIC_SQUAT_M = 0.19
TAIL_GEAR_STATIC_SQUAT_M = 0.17

# Fuselage cutaway slice planes (Blender Y) enclosing fw190-a8_cockpit.glb [-0.67, +0.755].
FUSELAGE_CUT_FRONT_Y = 0.85
FUSELAGE_CUT_REAR_Y = -0.88

# Exact vertical rudder hinge line sculpted in mgg8 Fin+Rudder.
RUDDER_HINGE_Y = -4.577
# Windscreen-to-sliding-hood split plane (matches windscreen main bow at Y=0.40).
CANOPY_HOOD_SPLIT_Y = 0.40

# ---------------------------------------------------------------------------
# Compatibility exports for build_fw190_cockpit.py (preserved untouched)
# ---------------------------------------------------------------------------

SPINNER_TIP_Y = 3.85
WINDSCREEN_S = 3.10
CANOPY_REAR_S = 4.50
SILL_Z = 0.62

CANOPY_WIDTH = [
    (3.10, 0.17), (3.24, 0.25), (3.40, 0.30), (3.70, 0.335),
    (4.00, 0.34), (4.20, 0.325), (4.35, 0.29), (4.45, 0.22),
    (4.55, 0.10),
]

_LEGACY_BP = None
_LEGACY_FUSELAGE_TOP = None
_LEGACY_CANOPY_TOP = None


def _ensure_legacy_bp():
    global _LEGACY_BP, _LEGACY_FUSELAGE_TOP, _LEGACY_CANOPY_TOP
    if _LEGACY_BP is None:
        _LEGACY_BP = Blueprint("fw190-a8", nose_y=SPINNER_TIP_Y, thrust_z=0.0)
        _LEGACY_FUSELAGE_TOP = _LEGACY_BP.top_curve(
            windows=[(_y(2.90), _y(4.60)), (_y(6.90), _y(9.2))],
            anchors=[
                (_y(2.85), 0.70), (_y(3.05), SILL_Z), (_y(4.42), SILL_Z),
                (_y(4.62), 0.70), (_y(5.40), 0.66), (_y(6.50), 0.56),
                (_y(8.62), 0.34),
            ],
            radius=2,
        )
        _LEGACY_CANOPY_TOP = _LEGACY_BP.top_curve(windows=[(_y(4.40), _y(4.62))], radius=1)


def _y(s: float) -> float:
    return SPINNER_TIP_Y - s


def FUSELAGE_TOP(y: float) -> float:
    _ensure_legacy_bp()
    return _LEGACY_FUSELAGE_TOP(y)


def canopy_ring(y, width, top, base, count=21, exponent=2.7):
    """Legacy superellipse canopy section used by build_fw190_cockpit.py."""
    power = 2.0 / exponent
    ring = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        c, s = math.cos(theta), math.sin(theta)
        x = width * math.copysign(abs(c) ** power, c)
        z = base + (top - base) * (abs(s) ** power)
        ring.append((x, y, z))
    return ring


def canopy_profile(y: float) -> tuple[float, float]:
    _ensure_legacy_bp()
    s = _LEGACY_BP.s(y)
    width = CANOPY_WIDTH[-1][1]
    for (s0, w0), (s1, w1) in zip(CANOPY_WIDTH, CANOPY_WIDTH[1:]):
        if s0 <= s <= s1:
            width = w0 + (w1 - w0) * (s - s0) / (s1 - s0)
            break
    else:
        if s < CANOPY_WIDTH[0][0]:
            width = CANOPY_WIDTH[0][1]
    top = max(_LEGACY_CANOPY_TOP(y), FUSELAGE_TOP(y) + 0.04)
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
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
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


def slice_fin_rudder(
    fin_rudder_obj: bpy.types.Object,
    hinge_y: float,
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
):
    """Split mgg8 Fin+Rudder cleanly along the vertical rudder hinge plane."""
    donor = fin_rudder_obj.copy()
    donor.data = fin_rudder_obj.data.copy()
    donor.name = "FinNormalDonor"
    collection.objects.link(donor)

    fin = _bisect_segment(fin_rudder_obj, donor, "Fin", hinge_y, None, collection, mat, cap_holes=True)
    rudder_pivot = Vector((0.0, hinge_y, 0.72))
    rudder = _bisect_segment(
        fin_rudder_obj, donor, "Rudder", None, hinge_y, collection, mat,
        pivot=rudder_pivot, cap_holes=True,
    )

    bpy.data.objects.remove(donor, do_unlink=True)
    bpy.data.objects.remove(fin_rudder_obj, do_unlink=True)
    return fin, rudder


# ---------------------------------------------------------------------------
# Island classification for mgg8 Fw 190 A-8/R6
# ---------------------------------------------------------------------------


def classify_airframe(islands: list[dict]) -> dict[str, list[dict]]:
    """Classify every topological island of joined mgg8 paint meshes (O4+O5+O6)."""
    groups: dict[str, list[dict]] = {
        "fuselage": [],
        "wings": [],
        "tailplane": [],
        "fin_rudder": [],
        "flap_l": [],
        "flap_r": [],
        "aileron_l": [],
        "aileron_r": [],
        "elevator_l": [],
        "elevator_r": [],
        "fillets": [],
        "aft_spine": [],
        "hood_frames": [],
        "canopy_frames": [],
        "gear_door_l": [],
        "gear_door_r": [],
        "details_painted": [],
    }
    for isl in islands:
        ctr = isl["ctr"]
        lo = isl["min"]
        hi = isl["max"]
        sz = isl["size"]

        if sz.y > 7.0 and sz.x < 1.5:
            groups["fuselage"].append(isl)
        elif sz.x > 10.0:
            groups["wings"].append(isl)
        elif sz.x > 3.2 and ctr.y < -3.2:
            groups["tailplane"].append(isl)
        elif ctr.y < -3.5 and hi.z > 1.2 and sz.y > 1.5 and abs(ctr.x) < 0.1:
            groups["fin_rudder"].append(isl)
        elif 2.0 < sz.x < 2.6 and 0.6 < abs(ctr.x) < 3.0 and -0.4 < ctr.y < 0.7:
            groups["flap_l" if ctr.x < 0 else "flap_r"].append(isl)
        elif 1.6 < sz.x < 2.2 and abs(ctr.x) > 3.0:
            groups["aileron_l" if ctr.x < 0 else "aileron_r"].append(isl)
        elif 1.3 < sz.x < 1.9 and ctr.y < -3.8 and abs(ctr.x) > 0.3:
            groups["elevator_l" if ctr.x < 0 else "elevator_r"].append(isl)
        elif sz.y > 2.4 and 0.25 < abs(ctr.x) < 0.70 and ctr.y > 0.0:
            groups["fillets"].append(isl)
        elif 0.8 < sz.y < 1.5 and -2.2 < ctr.y < -0.7 and hi.z > 0.7:
            groups["aft_spine"].append(isl)
        elif sz.z > 1.0 and lo.z < -1.0 and abs(ctr.x) > 1.6:
            groups["gear_door_l" if ctr.x < 0 else "gear_door_r"].append(isl)
        # Canopy hood frames (rear bow, front sliding bow, side rails, top DF mount)
        elif (
            (-0.95 < ctr.y < -0.80 and sz.x > 0.40 and hi.z > 0.70)
            or (0.34 < ctr.y < 0.46 and sz.x > 0.45 and hi.z > 0.85)
            or (sz.y > 1.2 and 0.20 < abs(ctr.x) < 0.36 and ctr.z > 0.45)
            or (sz.x < 0.12 and sz.y < 0.12 and lo.z > 0.88)
        ):
            groups["hood_frames"].append(isl)
        # Fixed windscreen frames (lower bow + diagonal side braces)
        elif (
            (0.78 < ctr.y < 0.90 and sz.x > 0.45 and hi.z > 0.65)
            or (0.3 < sz.y < 0.55 and 0.40 < ctr.y < 0.80 and abs(ctr.x) > 0.10 and lo.z > 0.65)
        ):
            groups["canopy_frames"].append(isl)
        else:
            groups["details_painted"].append(isl)

    return groups


def classify_hardware(islands: list[dict]) -> dict[str, list[dict]]:
    """Classify every topological island of mgg8's `Object_8` mesh."""
    groups: dict[str, list[dict]] = {
        "drop_decals": [],
        "prop_blades": [],
        "spinner_cone": [],
        "spinner_back": [],
        "oil_cooler_ring": [],
        "cooling_fan": [],
        "cowl_louvers": [],
        "exhaust_pipes": [],
        "mg131_barrels": [],
        "cannon_barrels": [],
        "cannon_ports": [],
        "etc501_rack": [],
        "gear_main_l_tyre": [],
        "gear_main_r_tyre": [],
        "gear_main_l_hub": [],
        "gear_main_r_hub": [],
        "gear_main_l_strut": [],
        "gear_main_r_strut": [],
        "gear_tail_tyre": [],
        "gear_tail_hub": [],
        "gear_tail_strut": [],
        "pitot_and_aerial": [],
        "cockpit_interior_ext": [],
        "cockpit_leather": [],
        "cockpit_dark": [],
        "cockpit_dials": [],
    }
    for isl in islands:
        nf = isl["n_faces"]
        ctr = isl["ctr"]
        lo = isl["min"]
        sz = isl["size"]
        rgb = isl["rgb"]

        # 1. Old 3D marking decals & tail swastika -> DROP!
        is_fuse_cross = -2.8 < ctr.y < -1.6 and sz.y > 0.75 and sz.z > 0.75 and nf >= 1000
        is_wing_cross = abs(ctr.x) > 3.1 and 0.4 < ctr.y < 1.6 and sz.y > 0.30 and sz.z < 0.25
        is_tail_swastika = ctr.y < -3.9 and lo.z > 0.50 and abs(ctr.x) < 0.08 and nf >= 1000
        if is_fuse_cross or is_wing_cross or is_tail_swastika:
            groups["drop_decals"].append(isl)
            continue

        # 2. 3 VDM propeller blades
        if ctr.y > 3.1 and (sz.x > 0.8 or sz.z > 0.8) and nf > 1500:
            groups["prop_blades"].append(isl)
            continue

        # 3. Spinner cone, backplate, oil cooler ring & 12-blade BMW 801 fan
        if ctr.y > 3.3 and abs(ctr.x) < 0.08 and sz.x > 0.4 and sz.y > 0.3:
            groups["spinner_cone"].append(isl)
            continue
        if ctr.y > 3.1 and abs(ctr.x) < 0.08 and sz.x > 0.38 and sz.y < 0.2:
            groups["spinner_back"].append(isl)
            continue
        if 2.9 < ctr.y < 3.15 and abs(ctr.x) < 0.08 and sz.x > 0.65:
            groups["oil_cooler_ring"].append(isl)
            continue
        if 3.15 < ctr.y < 3.30 and sz.y < 0.05 and nf == 108:
            groups["cooling_fan"].append(isl)
            continue

        # 4. Cowl cooling louvers & BMW 801 exhaust pipes
        if 1.4 < ctr.y < 1.9 and 0.50 < abs(ctr.x) < 0.65 and 0.10 < ctr.z < 0.50:
            groups["cowl_louvers"].append(isl)
            continue
        if 1.65 < ctr.y < 2.05 and 0.38 < abs(ctr.x) < 0.58 and -0.55 < ctr.z < -0.30:
            groups["exhaust_pipes"].append(isl)
            continue

        # 5. MG 131 nose barrels, MG 151/20 wing cannon barrels & muzzles
        if 2.8 < ctr.y < 3.3 and abs(ctr.x) < 0.16 and ctr.z > 0.35:
            groups["mg131_barrels"].append(isl)
            continue
        if 1.8 < ctr.y < 2.5 and abs(ctr.x) > 0.8 and -0.45 < ctr.z < -0.10:
            if sz.y > 0.2:
                groups["cannon_barrels"].append(isl)
            else:
                groups["cannon_ports"].append(isl)
            continue

        # 6. Main landing gear (L/R)
        if 1.2 < ctr.y < 2.5 and abs(ctr.x) > 1.55 and ctr.z < -0.35:
            side = "l" if ctr.x < 0 else "r"
            if lo.z < -1.8 and nf >= 1500:
                groups[f"gear_main_{side}_tyre"].append(isl)
            elif lo.z < -1.8 and 300 <= nf < 1500:
                groups[f"gear_main_{side}_hub"].append(isl)
            else:
                groups[f"gear_main_{side}_strut"].append(isl)
            continue

        # 7. Tail landing gear
        if ctr.y < -4.1 and ctr.z < -0.10:
            if nf >= 1500:
                groups["gear_tail_tyre"].append(isl)
            elif nf >= 200:
                groups["gear_tail_hub"].append(isl)
            else:
                groups["gear_tail_strut"].append(isl)
            continue

        # 8. ETC 501 centreline rack + sway braces
        if 0.4 < ctr.y < 1.5 and abs(ctr.x) < 0.22 and ctr.z < -0.75:
            groups["etc501_rack"].append(isl)
            continue

        # 9. Pitot tube, fin aerial post/wire, DF loop & ventral FuG 25a mast
        #    (skip stray 90 cm vertical under-wing wire at X=-0.87, replace with authentic swept Morane whip)
        if -1.0 < ctr.x < -0.75 and 0.7 < ctr.y < 1.1 and ctr.z < -0.45:
            continue
        if (
            ctr.x > 4.5
            or (ctr.z > 0.90 and ctr.y < -0.20)
            or (-3.0 < ctr.y < -1.7 and ctr.z < -0.35)
        ):
            groups["pitot_and_aerial"].append(isl)
            continue

        # 10. Cockpit interior visible through exterior canopy
        if 75 <= islands.index(isl) <= 82 or (rgb[0] > 0.65 and rgb[1] > 0.65):
            groups["cockpit_dials"].append(isl)
        elif rgb[0] > 0.25 and rgb[1] < 0.22 and rgb[2] < 0.18:
            groups["cockpit_leather"].append(isl)
        elif rgb[0] < 0.14 and rgb[1] < 0.14:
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
        box("LegacyFloor", (0.0, 0.0, -0.10), (0.62, 1.20, 0.04), cockpit_col, mats["interior"]),
        box("LegacyPanel", (0.0, 0.56, 0.43), (0.52, 0.04, 0.34), cockpit_col, mats["cockpit_dark"]),
        box("LegacySeat", (0.0, -0.24, 0.22), (0.38, 0.06, 0.44), cockpit_col, mats["leather"]),
    ]
    static = join_meshes("CockpitStatic", parts, cockpit_col)
    parent_keep(static, root)
    needles = [
        ("NeedleAirspeed", (-0.11, 0.535, 0.50), 0.024),
        ("NeedleAltimeter", (0.00, 0.535, 0.50), 0.024),
        ("NeedleRpm", (0.11, 0.535, 0.50), 0.024),
        ("NeedleManifold", (-0.11, 0.535, 0.41), 0.022),
        ("NeedleCoolant", (0.00, 0.535, 0.41), 0.022),
        ("NeedleFuel", (0.11, 0.535, 0.41), 0.022),
        ("NeedleOil", (0.18, 0.535, 0.41), 0.018),
    ]
    for nname, pos, length in needles:
        nd = gauge_needle(nname, pos, length, cockpit_col, mats["needle"])
        parent_keep(nd, root)
    return root


# ---------------------------------------------------------------------------
# Materials
# ---------------------------------------------------------------------------


def create_materials(texture_dir: str) -> dict[str, bpy.types.Material]:
    paint_path = os.path.join(texture_dir, "fw190_paint_albedo.png")
    normal_path = os.path.join(texture_dir, "fw190_camo_normal.png")
    orm_path = os.path.join(texture_dir, "fw190_camo_orm.png")

    if not os.path.exists(paint_path):
        import shutil
        src = os.path.join(texture_dir, "fw190_camo_albedo.png")
        if os.path.exists(src):
            shutil.copyfile(src, paint_path)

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
        "prop_blade": material("prop_blade", (0.022, 0.028, 0.022), roughness=0.40, metallic=0.06),
        "hot_steel": material("hot_steel", (0.088, 0.056, 0.044), roughness=0.56, metallic=0.72),
        "exhaust_bore": material("exhaust_bore", (0.008, 0.008, 0.009), roughness=0.95, metallic=0.0),
        "gun_metal": material("gun_metal", (0.055, 0.058, 0.064), roughness=0.38, metallic=0.82),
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
# Detailed inward-retracting Fw 190 A-8 wheel wells & main undercarriage
# ---------------------------------------------------------------------------


def _wing_surface_z(bvh, x: float, y: float) -> tuple[float, float]:
    h_lo, _, _, _ = bvh.ray_cast(Vector((x, y, -2.0)), Vector((0.0, 0.0, 1.0)), 4.0)
    h_hi, _, _, _ = bvh.ray_cast(Vector((x, y, 2.0)), Vector((0.0, 0.0, -1.0)), 4.0)
    z_lo = h_lo.z if h_lo is not None else -0.42
    z_hi = h_hi.z if h_hi is not None else -0.15
    return z_lo, z_hi


def carve_and_build_wheel_wells(
    wing_obj: bpy.types.Object, mats: dict[str, bpy.types.Material], exterior: bpy.types.Collection
) -> list[bpy.types.Object]:
    """Carve recessed Fw 190 A-8 circular wheel bays + leg troughs into the lower wing
    skin and construct RLM 02 liners, ribs, retract jacks, and hydraulic lines."""
    from mathutils.bvhtree import BVHTree

    wing_obj.data.calc_loop_triangles()
    w_verts = [wing_obj.matrix_world @ v.co for v in wing_obj.data.vertices]
    w_tris = [tuple(t.vertices) for t in wing_obj.data.loop_triangles]
    bvh = BVHTree.FromPolygons(w_verts, w_tris, all_triangles=True)

    well_parts: list[bpy.types.Object] = []

    bm = bmesh.new()
    bm.from_mesh(wing_obj.data)
    bm.faces.ensure_lookup_table()

    def _in_well_footprint(x: float, y: float, pad: float = 0.0) -> bool:
        ax = abs(x)
        if math.hypot(ax - 0.98, y - 1.88) < (0.355 + pad):
            return True
        if (1.22 - pad) < ax < (2.02 + pad):
            y_mid = 1.84 - 0.07 * (ax - 1.22)
            if abs(y - y_mid) < (0.105 + pad):
                return True
        return False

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

    del_faces = [
        f for f in bm.faces
        if f.normal.z < -0.35 and _in_well_footprint(f.calc_center_median().x, f.calc_center_median().y, pad=-0.005)
    ]
    if del_faces:
        bmesh.ops.delete(bm, geom=del_faces, context="FACES")
    bm.to_mesh(wing_obj.data)
    bm.free()
    wing_obj.data.update()

    for sign, sfx in ((-1.0, "L"), (1.0, "R")):
        cx, cy, rad = sign * 0.98, 1.88, 0.365
        z_lo_c, z_hi_c = _wing_surface_z(bvh, cx, cy)
        bay_roof_z = min(z_hi_c - 0.065, z_lo_c + 0.160)

        n_seg = 24
        liner_verts, liner_faces, roof_verts, lip_verts, lip_faces = [], [], [], [], []
        for i in range(n_seg):
            ang = math.tau * i / n_seg
            px = cx + rad * math.cos(ang)
            py = cy + rad * math.sin(ang)
            zlo, zhi = _wing_surface_z(bvh, px, py)
            z_bot = zlo - 0.002
            z_top = min(zhi - 0.065, zlo + 0.160)
            liner_verts.append((px, py, z_bot))
            liner_verts.append((px, py, z_top))
            roof_verts.append((px, py, z_top))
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
            in_trough_gap = (
                (sign > 0 and px_m > cx + 0.18 and 1.72 < py_m < 1.98)
                or (sign < 0 and px_m < cx - 0.18 and 1.72 < py_m < 1.98)
            )
            a0, a1 = 2 * i, 2 * i + 1
            b0, b1 = 2 * ni, 2 * ni + 1
            if not in_trough_gap:
                liner_faces.append((a0, a1, b1, b0))
                lip_faces.append((a0, b0, b1, a1))

        roof_idx = len(liner_verts)
        liner_verts.append((cx, cy, bay_roof_z + 0.012))
        liner_verts.extend(roof_verts)
        for i in range(n_seg):
            ni = (i + 1) % n_seg
            liner_faces.append((roof_idx, roof_idx + 1 + ni, roof_idx + 1 + i))

        well_parts.append(mesh_object(f"WheelWellLiner_{sfx}", liner_verts, liner_faces, exterior, mats["wheel_well"], smooth=True))
        well_parts.append(mesh_object(f"WheelWellRim_{sfx}", lip_verts, lip_faces, exterior, mats["wheel_well_rib"], smooth=False))

        # Outboard leg retract trough (from circular bay |x|=1.25 to strut trunnion |x|=2.02)
        t_x0, t_x1 = sign * 1.24, sign * 2.02
        t_y0_a, t_y0_b = 1.73, 1.95
        t_y1_a, t_y1_b = 1.67, 1.89
        corners_2d = [(t_x0, t_y0_a), (t_x1, t_y1_a), (t_x1, t_y1_b), (t_x0, t_y0_b)]
        if sign < 0:
            corners_2d = list(reversed(corners_2d))
        tb_v, tt_v = [], []
        for px, py in corners_2d:
            zlo, zhi = _wing_surface_z(bvh, px, py)
            tb_v.append((px, py, zlo - 0.002))
            tt_v.append((px, py, min(zhi - 0.068, zlo + 0.130)))
        t_verts = tb_v + tt_v
        t_faces = [(7, 6, 5, 4), (0, 4, 5, 1), (2, 6, 7, 3)]
        t_faces.append((1, 5, 6, 2) if sign > 0 else (3, 7, 4, 0))
        well_parts.append(mesh_object(f"WheelWellTrough_{sfx}", t_verts, t_faces, exterior, mats["wheel_well"], smooth=False))

        # Rim collar around leg trough
        tl_v, tl_f = [], []
        pad_y, pad_x = 0.038, 0.030
        t_inner = [(t_x0, t_y0_a), (t_x1, t_y1_a), (t_x1, t_y1_b), (t_x0, t_y0_b)]
        t_outer = [
            (t_x0, t_y0_a - pad_y),
            (t_x1 + sign * pad_x, t_y1_a - pad_y),
            (t_x1 + sign * pad_x, t_y1_b + pad_y),
            (t_x0, t_y0_b + pad_y),
        ]
        for (ix, iy), (ox, oy) in zip(t_inner, t_outer):
            zi, _ = _wing_surface_z(bvh, ix, iy)
            zo, _ = _wing_surface_z(bvh, ox, oy)
            tl_v.append((ix, iy, zi - 0.004))
            tl_v.append((ox, oy, zo - 0.004))
        for ea, eb in ((0, 1), (1, 2), (2, 3)):
            tl_f.append((2 * ea, 2 * eb, 2 * eb + 1, 2 * ea + 1))
        well_parts.append(mesh_object(f"WheelWellTroughRim_{sfx}", tl_v, tl_f, exterior, mats["wheel_well_rib"], smooth=False))

        # 3 structural wing ribs inside circular bay roof
        for rx_off in (-0.15, 0.0, 0.15):
            rx = cx + sign * rx_off
            half_chord_rib = math.sqrt(max(0.01, (rad - 0.035) ** 2 - rx_off * rx_off))
            zlo_r, zhi_r = _wing_surface_z(bvh, rx, cy)
            z_roof = min(zhi_r - 0.070, zlo_r + 0.155)
            well_parts.append(box(f"WellRib_{sfx}_{rx_off:+.2f}", (rx, cy, z_roof - 0.016), (0.012, half_chord_rib * 1.80, 0.028), exterior, mats["wheel_well_rib"]))

        # Electric/hydraulic retract screw & brake hose inside trough
        j_a = (sign * 1.32, 1.86, _wing_surface_z(bvh, sign * 1.32, 1.86)[0] + 0.090)
        j_mid = (sign * 1.66, 1.83, _wing_surface_z(bvh, sign * 1.66, 1.83)[0] + 0.082)
        j_b = (sign * 1.96, 1.79, _wing_surface_z(bvh, sign * 1.96, 1.79)[0] + 0.068)
        well_parts.append(cylinder_between(f"RetractJackBody_{sfx}", j_a, j_mid, 0.019, exterior, mats["wheel_well_rib"], vertices=10))
        well_parts.append(cylinder_between(f"RetractJackRod_{sfx}", j_mid, j_b, 0.010, exterior, mats["chrome"], vertices=10))
        hyd_pts = [
            (sign * 0.85, 1.68, _wing_surface_z(bvh, sign * 0.85, 1.68)[0] + 0.090),
            (sign * 1.25, 1.73, _wing_surface_z(bvh, sign * 1.25, 1.73)[0] + 0.088),
            (sign * 1.65, 1.70, _wing_surface_z(bvh, sign * 1.65, 1.70)[0] + 0.082),
            (sign * 1.94, 1.72, _wing_surface_z(bvh, sign * 1.94, 1.72)[0] + 0.075),
        ]
        well_parts.append(tube_from_points(f"WellHydLine_{sfx}", hyd_pts, 0.005, exterior, mats["hydraulic_brass"], resolution=1))

    return well_parts


def build_detailed_tyre_and_hub(
    suffix: str,
    sign: float,
    tyre_isls: list[dict],
    squat: float,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[Vector, list[bpy.types.Object], list[bpy.types.Object]]:
    """Build a crisp 700x175 mm Fw 190 main tyre + Luftwaffe pressed-alloy hub & inner brake drum."""
    pts = [p for isl in tyre_isls for p in isl["coords"]]
    cx = 0.5 * (min(p.x for p in pts) + max(p.x for p in pts))
    cy = 0.5 * (min(p.y for p in pts) + max(p.y for p in pts))
    cz = 0.5 * (min(p.z for p in pts) + max(p.z for p in pts)) + squat
    r_outer = 0.5 * (max(p.z for p in pts) - min(p.z for p in pts))  # ~0.343 m
    half_w = 0.5 * (max(p.x for p in pts) - min(p.x for p in pts))   # ~0.088 m
    r_rim = r_outer * 0.51

    center = Vector((cx, cy, cz))
    tread_g = 0.0065
    prof = [
        (-half_w * 0.72, r_rim, False),
        (-half_w * 0.88, r_rim + 0.014, False),
        (-half_w * 0.99, r_rim + 0.056, False),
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
        (half_w * 0.99, r_rim + 0.056, False),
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
    out_x = center.x - sign * (half_w * 0.55)  # Fw 190 axle faces OUTBOARD (wait: strut is OUTBOARD of wheel!)
    # Wait: in mgg8, wheel X is ±1.750 and strut X is ±1.985 (strut is OUTBOARD of wheel on Fw 190!).
    # So the visible hub face is INBOARD (-sign), and the strut/brake drum attaches OUTBOARD (+sign)!
    inboard_x = center.x - sign * (half_w * 0.62)
    outboard_x = center.x + sign * (half_w * 0.66)

    parts.append(cylinder(f"GearRim_{suffix}", (center.x, center.y, center.z), r_rim + 0.005, half_w * 1.24, exterior, mats["metal_hub"], axis=(1.0, 0.0, 0.0), vertices=24))
    parts.append(cylinder(f"GearHubRecess_{suffix}", (inboard_x + sign * 0.015, center.y, center.z), r_rim * 0.80, 0.018, exterior, mats["dark"], axis=(1.0, 0.0, 0.0), vertices=20))
    rim_ring_pts = [
        (inboard_x + sign * 0.003, center.y + (r_rim * 0.86) * math.cos(math.tau * k / 20), center.z + (r_rim * 0.86) * math.sin(math.tau * k / 20))
        for k in range(21)
    ]
    parts.append(tube_from_points(f"GearRimBead_{suffix}", rim_ring_pts, 0.013, exterior, mats["metal_hub"], resolution=1))
    parts.append(cylinder(f"GearAxleCap_{suffix}", (inboard_x - sign * 0.006, center.y, center.z), 0.044, 0.036, exterior, mats["metal_strut"], axis=(1.0, 0.0, 0.0), vertices=12))
    # 8 radial hub web ribs on inboard face
    for k in range(8):
        ang = math.tau * k / 8.0
        sa_v = Vector((inboard_x - sign * 0.002, center.y + 0.038 * math.cos(ang), center.z + 0.038 * math.sin(ang)))
        sb_v = Vector((inboard_x + sign * 0.004, center.y + (r_rim * 0.84) * math.cos(ang), center.z + (r_rim * 0.84) * math.sin(ang)))
        parts.append(cylinder_between(f"GearSpoke{k}_{suffix}", sa_v, sb_v, 0.013, exterior, mats["metal_hub"], vertices=8))

    brake_parts: list[bpy.types.Object] = [
        cylinder(f"GearBrakeDrum_{suffix}", (outboard_x, center.y, center.z), r_rim * 0.72, 0.044, exterior, mats["dark"], axis=(1.0, 0.0, 0.0), vertices=18)
    ]
    return center, parts, brake_parts


def build_oleo_hardware(
    suffix: str,
    sign: float,
    wheel_center: Vector,
    squat: float,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[list[bpy.types.Object], list[bpy.types.Object]]:
    """Build Fw 190 chrome oleo piston, dust-wiper collar, articulated aft torque
    scissors, axle fork, and flexible hydraulic brake hose."""
    upper_parts: list[bpy.types.Object] = []
    lower_parts: list[bpy.types.Object] = []

    p_top = Vector((sign * 1.985, 1.79, -0.44))
    p_bot = Vector((sign * 1.970, 2.08, -1.72 + squat))
    axis = (p_bot - p_top).normalized()
    length = (p_bot - p_top).length

    def along(t: float) -> Vector:
        return p_top + axis * (t * length)

    aft = Vector((0.0, -1.0, 0.0))
    aft = (aft - axis * aft.dot(axis)).normalized()
    out_dir = Vector((sign, 0.0, 0.0))
    out_dir = (out_dir - axis * out_dir.dot(axis)).normalized()

    # Upper main strut cylinder + diagonal inward drag brace
    upper_parts.append(cylinder_between(f"GearUpperStrut_{suffix}", p_top, along(0.68), 0.048, exterior, mats["metal_strut"], vertices=16))
    upper_parts.append(cylinder_between(f"GearDragBrace_{suffix}", Vector((sign * 1.62, 1.48, -0.43)), along(0.42), 0.024, exterior, mats["metal_strut"], vertices=10))
    upper_parts.append(cylinder_between(f"OleoGlandSeal_{suffix}", along(0.64), along(0.70), 0.052, exterior, mats["dark"], vertices=16))

    # Chrome sliding lower oleo piston + axle fork into wheel hub
    lower_parts.append(cylinder_between(f"OleoChromePiston_{suffix}", along(0.58), p_bot, 0.036, exterior, mats["chrome"], vertices=16))
    lower_parts.append(cylinder_between(f"GearAxleStub_{suffix}", p_bot, wheel_center, 0.034, exterior, mats["metal_strut"], vertices=12))

    # Articulated aft torque scissors
    lug_hi = along(0.60) + aft * 0.048
    knuckle = along(0.78) + aft * 0.135
    lug_lo = along(0.95) + aft * 0.044
    for side_off in (-0.018, 0.018):
        off_v = out_dir * side_off
        upper_parts.append(cylinder_between(f"ScissorUpper_{suffix}_{side_off:+.2f}", lug_hi + off_v, knuckle + off_v, 0.010, exterior, mats["metal_strut"], vertices=8))
        lower_parts.append(cylinder_between(f"ScissorLower_{suffix}_{side_off:+.2f}", knuckle + off_v, lug_lo + off_v, 0.010, exterior, mats["metal_strut"], vertices=8))
    for name_k, pt_k, target_list in (
        ("ScissorLugHi", lug_hi, upper_parts),
        ("ScissorKnuckle", knuckle, upper_parts),
        ("ScissorLugLo", lug_lo, lower_parts),
    ):
        target_list.append(cylinder_between(f"{name_k}_{suffix}", pt_k - out_dir * 0.026, pt_k + out_dir * 0.026, 0.012, exterior, mats["dark"], vertices=10))

    # Flexible hydraulic brake hose looping down aft face of leg to brake drum
    brake_pts = [
        along(0.08) + aft * 0.048,
        along(0.35) + aft * 0.052,
        along(0.62) + aft * 0.056,
        along(0.76) + aft * 0.105,
        along(0.90) + aft * 0.075,
        p_bot + Vector((-sign * 0.05, -0.02, 0.02)),
        Vector((wheel_center.x + sign * 0.06, wheel_center.y, wheel_center.z)),
    ]
    upper_parts.append(tube_from_points(f"BrakeHose_{suffix}", brake_pts, 0.007, exterior, mats["dark"], resolution=1))
    lower_parts.append(cylinder_between(f"BrakeUnion_{suffix}", brake_pts[-2], brake_pts[-1], 0.010, exterior, mats["hydraulic_brass"], vertices=8))

    # Door standoff brackets
    for td in (0.26, 0.56):
        pa = along(td)
        pb = pa + out_dir * 0.055 + Vector((0.0, -0.015, 0.0))
        upper_parts.append(cylinder_between(f"DoorBracket_{suffix}_{td:.2f}", pa, pb, 0.009, exterior, mats["metal_strut"], vertices=8))

    return upper_parts, lower_parts


# ---------------------------------------------------------------------------
# Main build pipeline
# ---------------------------------------------------------------------------


def main() -> None:
    fast = os.environ.get("AIRCRAFT_FAST", "0") == "1"
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    mgg8_glb = os.path.join(
        root, "art", "reference-models", "fw190-a8r6-mgg8", "focke-wulf_fw_190_a-8r6.glb"
    )
    model_dir = os.path.join(root, "game", "assets", "aircraft", "fw190-a8", "model")
    source_dir = os.path.join(root, "art", "aircraft", "fw190-a8")
    texture_dir = os.path.join(model_dir, "textures")
    os.makedirs(texture_dir, exist_ok=True)
    os.makedirs(source_dir, exist_ok=True)

    # 1. Import mgg8 CC0 source mesh into a fresh scene and align to Iron Skies frame.
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=mgg8_glb)

    pitch_rad = math.radians(MGG8_PITCH_DEG)
    m_rot = Matrix.Rotation(-pitch_rad, 4, "X") @ Matrix.Rotation(math.pi, 4, "Z")
    for obj in list(bpy.context.scene.objects):
        if obj.type == "MESH":
            obj.data.transform(m_rot @ obj.matrix_world)
            obj.matrix_world = Matrix.Identity(4)

    cowl_pts = [v.co for v in bpy.data.objects["Object_12"].data.vertices]
    raw_tz = 0.5 * (min(p.z for p in cowl_pts) + max(p.z for p in cowl_pts))
    raw_ny = max(
        v.co.y for o in bpy.context.scene.objects if o.type == "MESH" for v in o.data.vertices
    )
    shift = Vector((0.0, NOSE_Y - raw_ny, THRUST_Z - raw_tz))
    m_shift = Matrix.Translation(shift)
    for obj in list(bpy.context.scene.objects):
        if obj.type == "MESH":
            obj.data.transform(m_shift)

    # Join the 3 paint-split airframe meshes (Object_4, Object_5, Object_6) so
    # every component becomes one topological island.
    bpy.ops.object.select_all(action="DESELECT")
    for n in ("Object_4", "Object_5", "Object_6"):
        bpy.data.objects[n].select_set(True)
    bpy.context.view_layer.objects.active = bpy.data.objects["Object_4"]
    bpy.ops.object.join()
    airframe_src = bpy.context.view_layer.objects.active

    air_islands = extract_islands(airframe_src, weld_dist=0.0003)
    hw_islands = extract_islands(bpy.data.objects["Object_8"], weld_dist=0.0002)
    glass_islands = extract_islands(bpy.data.objects["Object_10"], weld_dist=0.0002)
    cowl_lip_islands = extract_islands(bpy.data.objects["Object_12"], weld_dist=0.0002)
    nav_green_isl = extract_islands(bpy.data.objects["Object_14"], weld_dist=0.0002)
    nav_red_isl = extract_islands(bpy.data.objects["Object_16"], weld_dist=0.0002)
    nav_tail_isl = extract_islands(bpy.data.objects["Object_18"], weld_dist=0.0002)

    air_grp = classify_airframe(air_islands)
    hw_grp = classify_hardware(hw_islands)

    print(
        f"[fw190] mgg8 islands: airframe={len(air_islands)}, hardware={len(hw_islands)} "
        f"(dropped decals={len(hw_grp['drop_decals'])} islands, "
        f"{sum(i['n_faces'] for i in hw_grp['drop_decals'])} faces)"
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
        decimate_ratio=0.22,
        split_angle_deg=180.0,
    )
    fuselage_front, fuselage_center, fuselage_rear = slice_fuselage(
        fuse_raw, FUSELAGE_CUT_FRONT_Y, FUSELAGE_CUT_REAR_Y, exterior, mats["airframe"]
    )
    if air_grp["aft_spine"]:
        spine_obj = make_mesh_from_islands(
            "AftCanopySpine", air_grp["aft_spine"], exterior, mats["airframe"],
            decimate_ratio=0.45, split_angle_deg=38.0,
        )
        fuselage_rear = join_meshes("FuselageRear", [fuselage_rear, spine_obj], exterior)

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
            name, isls, exterior, mats["airframe"], pivot=pivot, decimate_ratio=decimate, split_angle_deg=28.0
        )

    build_hinged_surface("FlapL", air_grp["flap_l"], 0.16)
    build_hinged_surface("FlapR", air_grp["flap_r"], 0.16)
    build_hinged_surface("AileronL", air_grp["aileron_l"], 0.16)
    build_hinged_surface("AileronR", air_grp["aileron_r"], 0.16)
    build_hinged_surface("ElevatorL", air_grp["elevator_l"], 0.14)
    build_hinged_surface("ElevatorR", air_grp["elevator_r"], 0.14)

    fin_rudder_raw = make_mesh_from_islands(
        "FinRudderIntact", air_grp["fin_rudder"], exterior, mats["airframe"],
        decimate_ratio=0.20, split_angle_deg=34.0,
    )
    fin_obj, _ = slice_fin_rudder(fin_rudder_raw, RUDDER_HINGE_Y, exterior, mats["airframe"])

    # --- Static painted airframe (ExteriorStatic) ---
    wing_obj = make_mesh_from_islands("Wing", air_grp["wings"], exterior, mats["airframe"], decimate_ratio=0.20, split_angle_deg=28.0)
    well_hw_parts = carve_and_build_wheel_wells(wing_obj, mats, exterior)
    static_painted = [
        wing_obj,
        fin_obj,
        make_mesh_from_islands("Tailplane", air_grp["tailplane"], exterior, mats["airframe"], decimate_ratio=0.14, split_angle_deg=28.0),
        make_mesh_from_islands("WingFillets", air_grp["fillets"], exterior, mats["airframe"], decimate_ratio=0.45, split_angle_deg=42.0),
        make_mesh_from_islands("PaintedDetails", air_grp["details_painted"], exterior, mats["airframe"], decimate_ratio=0.65, split_angle_deg=38.0),
        make_mesh_from_islands("CowlLip", cowl_lip_islands, exterior, mats["airframe"], decimate_ratio=0.75, split_angle_deg=45.0),
        make_mesh_from_islands("SpinnerCone", hw_grp["spinner_cone"], exterior, mats["airframe"], decimate_ratio=0.65, split_angle_deg=45.0),
    ]
    join_meshes("ExteriorStatic", static_painted, exterior)

    # --- Static unpainted exterior hardware ---
    hardware_parts = list(well_hw_parts)
    # Dark radial engine recess behind the 12-blade cooling fan
    hardware_parts.append(
        cylinder("CowlRecess", (0.0, 2.94, THRUST_Z), 0.42, 0.04, exterior, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=24)
    )
    if hw_grp["spinner_back"]:
        hardware_parts.append(make_mesh_from_islands("SpinnerBack", hw_grp["spinner_back"], exterior, mats["dark"], split_angle_deg=42.0))
    if hw_grp["oil_cooler_ring"]:
        hardware_parts.append(make_mesh_from_islands("OilCoolerRing", hw_grp["oil_cooler_ring"], exterior, mats["gun_metal"], split_angle_deg=42.0))
    if hw_grp["cowl_louvers"]:
        hardware_parts.append(make_mesh_from_islands("CowlLouvers", hw_grp["cowl_louvers"], exterior, mats["dark"], split_angle_deg=42.0))
    if hw_grp["exhaust_pipes"]:
        hardware_parts.append(make_mesh_from_islands("Exhausts", hw_grp["exhaust_pipes"], exterior, mats["hot_steel"], split_angle_deg=42.0))
    if hw_grp["mg131_barrels"]:
        hardware_parts.append(make_mesh_from_islands("MG131Barrels", hw_grp["mg131_barrels"], exterior, mats["gun_metal"], split_angle_deg=42.0))
    if hw_grp["cannon_barrels"]:
        hardware_parts.append(make_mesh_from_islands("CannonBarrels", hw_grp["cannon_barrels"], exterior, mats["gun_metal"], split_angle_deg=42.0))
    if hw_grp["cannon_ports"]:
        hardware_parts.append(make_mesh_from_islands("GunPorts", hw_grp["cannon_ports"], exterior, mats["exhaust_bore"], split_angle_deg=60.0))
    if hw_grp["etc501_rack"]:
        hardware_parts.append(make_mesh_from_islands("ETC501Rack", hw_grp["etc501_rack"], exterior, mats["dark"], split_angle_deg=42.0))
    if hw_grp["pitot_and_aerial"]:
        hardware_parts.append(make_mesh_from_islands("PitotAerial", hw_grp["pitot_and_aerial"], exterior, mats["gun_metal"], split_angle_deg=42.0))
    # Authentic swept-aft FuG 16ZY Morane whip under port wing
    hardware_parts.append(cylinder_between("MoraneWhip", (-2.42, 0.42, -0.27), (-2.42, 0.22, -0.51), 0.005, exterior, mats["dark"], vertices=8))
    if nav_green_isl:
        hardware_parts.append(make_mesh_from_islands("NavGreen", nav_green_isl, exterior, mats["starboard_lens"], split_angle_deg=60.0))
    if nav_red_isl:
        hardware_parts.append(make_mesh_from_islands("NavRed", nav_red_isl, exterior, mats["port_lens"], split_angle_deg=60.0))
    if nav_tail_isl:
        hardware_parts.append(make_mesh_from_islands("NavTail", nav_tail_isl, exterior, mats["tail_lens"], split_angle_deg=60.0))
    if hardware_parts:
        join_meshes("ExteriorHardware", hardware_parts, exterior)

    # --- Propeller (EMPTY at thrust axis, 3 VDM PropBlade0..2 + 12-blade CoolingFan) ---
    blade_pts = [p for isl in hw_grp["prop_blades"] for p in isl["coords"]]
    prop_y = sum(p.y for p in blade_pts) / len(blade_pts)
    prop_pivot = Vector((0.0, prop_y, THRUST_Z))
    prop_empty = empty("Propeller", prop_pivot, exterior)
    for b_idx, isl in enumerate(hw_grp["prop_blades"]):
        blade_obj = make_mesh_from_islands(
            f"PropBlade{b_idx}", [isl], exterior, mats["prop_blade"],
            pivot=prop_pivot, decimate_ratio=0.28, split_angle_deg=38.0,
        )
        parent_keep(blade_obj, prop_empty)
    if hw_grp["cooling_fan"]:
        fan_obj = make_mesh_from_islands(
            "CoolingFan", hw_grp["cooling_fan"], exterior, mats["gun_metal"],
            pivot=prop_pivot, decimate_ratio=1.0, split_angle_deg=42.0,
        )
        parent_keep(fan_obj, prop_empty)

    # --- Fixed windscreen glazing (Canopy) + Sliding hood (CanopyHood parented under Canopy) ---
    # Parenting CanopyHood under Canopy ensures AircraftVisual.SetCockpitView hides both
    # the windscreen and sliding blown hood cleanly in cockpit view without C# changes.
    main_glass_isls = [isl for isl in glass_islands if isl["n_faces"] > 50]
    inner_sight_glass = [isl for isl in glass_islands if isl["n_faces"] <= 50]

    raw_glass = make_mesh_from_islands(
        "CanopyGlassIntact", main_glass_isls, exterior, mats["glass"], decimate_ratio=1.0, split_angle_deg=180.0
    )
    canopy_windscreen = _bisect_segment(raw_glass, None, "Canopy", CANOPY_HOOD_SPLIT_Y, None, exterior, mats["glass"])
    hood_glass_obj = _bisect_segment(raw_glass, None, "CanopyHoodGlass", None, CANOPY_HOOD_SPLIT_Y, exterior, mats["glass"])
    bpy.data.objects.remove(raw_glass, do_unlink=True)

    canopy_hood_empty = empty("CanopyHood", (0.0, 0.0, 0.0), exterior)
    parent_keep(canopy_hood_empty, canopy_windscreen)
    parent_keep(hood_glass_obj, canopy_hood_empty)
    if air_grp["hood_frames"]:
        hood_frame_obj = make_mesh_from_islands(
            "CanopyHoodFrame", air_grp["hood_frames"], exterior, mats["airframe"], split_angle_deg=42.0
        )
        parent_keep(hood_frame_obj, canopy_hood_empty)

    legacy_frame_parts = []
    if air_grp["canopy_frames"]:
        legacy_frame_parts.append(
            make_mesh_from_islands("CanopyFramesPainted", air_grp["canopy_frames"], exterior, mats["airframe"], split_angle_deg=42.0)
        )
    if inner_sight_glass:
        legacy_frame_parts.append(make_mesh_from_islands("ExtSightGlass", inner_sight_glass, exterior, mats["glass"], split_angle_deg=45.0))
    if hw_grp["cockpit_interior_ext"]:
        legacy_frame_parts.append(make_mesh_from_islands("ExtCockpitTub", hw_grp["cockpit_interior_ext"], exterior, mats["interior"], decimate_ratio=0.70, split_angle_deg=45.0))
    if hw_grp["cockpit_leather"]:
        legacy_frame_parts.append(make_mesh_from_islands("ExtCockpitSeat", hw_grp["cockpit_leather"], exterior, mats["leather"], split_angle_deg=45.0))
    if hw_grp["cockpit_dark"]:
        legacy_frame_parts.append(make_mesh_from_islands("ExtCockpitDark", hw_grp["cockpit_dark"], exterior, mats["cockpit_dark"], split_angle_deg=45.0))
    if hw_grp["cockpit_dials"]:
        legacy_frame_parts.append(make_mesh_from_islands("ExtCockpitDials", hw_grp["cockpit_dials"], exterior, mats["gauge_face"], split_angle_deg=45.0))
    if legacy_frame_parts:
        join_meshes("CanopyFrameLegacy", legacy_frame_parts, exterior)

    # --- Landing gear: GearMainL, GearMainR (articulated oleo + spinning wheel), GearTail ---
    for side, suffix, sign in (("l", "L", -1.0), ("r", "R", 1.0)):
        pivot = Vector((sign * 1.985, 1.79, -0.44))
        gear_empty = empty(f"GearMain{suffix}", pivot, exterior)

        squat = MAIN_GEAR_STATIC_SQUAT_M
        wheel_center, wheel_spin_parts, brake_parts = build_detailed_tyre_and_hub(
            suffix, sign, hw_grp[f"gear_main_{side}_tyre"], squat, mats, exterior
        )
        oleo_upper, oleo_lower = build_oleo_hardware(suffix, sign, wheel_center, squat, mats, exterior)

        upper_parts = list(oleo_upper)
        lower_door_parts = []
        if air_grp[f"gear_door_{side}"]:
            door_full = make_mesh_from_islands(
                f"GearDoorRaw_{suffix}", air_grp[f"gear_door_{side}"], exterior, mats["airframe"],
                pivot=Vector((0.0, 0.0, 0.0)), split_angle_deg=42.0,
            )
            # Split gear door at z=-1.38: upper leg fairing stays on GearAssembly,
            # lower wheel cover rides on GearOleoPiston shifted up by static squat!
            bm_up = bmesh.new()
            bm_up.from_mesh(door_full.data)
            del_lo = [f for f in bm_up.faces if f.calc_center_median().z < -1.38]
            if del_lo:
                bmesh.ops.delete(bm_up, geom=del_lo, context="FACES")
            bm_up.to_mesh(door_full.data)
            bm_up.free()
            door_full.data.transform(Matrix.Translation(-pivot))
            door_full.location = pivot
            door_full.name = f"GearDoor{suffix}"
            upper_parts.append(door_full)

            door_lo = make_mesh_from_islands(
                f"GearDoorLower_{suffix}", air_grp[f"gear_door_{side}"], exterior, mats["airframe"],
                pivot=Vector((0.0, 0.0, 0.0)), split_angle_deg=42.0, z_shift=squat,
            )
            bm_lo = bmesh.new()
            bm_lo.from_mesh(door_lo.data)
            del_up = [f for f in bm_lo.faces if f.calc_center_median().z >= (-1.38 + squat)]
            if del_up:
                bmesh.ops.delete(bm_lo, geom=del_up, context="FACES")
            bm_lo.to_mesh(door_lo.data)
            bm_lo.free()
            lower_door_parts.append(door_lo)

        assembly = join_meshes(f"GearAssembly{suffix}", upper_parts, exterior)
        parent_keep(assembly, gear_empty)

        oleo_empty = empty(f"GearOleo{suffix}", wheel_center, exterior)
        parent_keep(oleo_empty, gear_empty)
        oleo_piston = join_meshes(f"GearOleoPiston{suffix}", oleo_lower + brake_parts + lower_door_parts, exterior)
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

    # Tail gear
    tail_strut_pts = [p for isl in hw_grp["gear_tail_strut"] for p in isl["coords"]]
    tail_pivot = Vector((0.0, sum(p.y for p in tail_strut_pts) / len(tail_strut_pts), max(p.z for p in tail_strut_pts)))
    tail_empty = empty("GearTail", tail_pivot, exterior)
    tsquat = TAIL_GEAR_STATIC_SQUAT_M
    tail_tyre_pts = [p for isl in hw_grp["gear_tail_tyre"] for p in isl["coords"]]
    tail_wheel_center = Vector((
        0.5 * (min(p.x for p in tail_tyre_pts) + max(p.x for p in tail_tyre_pts)),
        0.5 * (min(p.y for p in tail_tyre_pts) + max(p.y for p in tail_tyre_pts)),
        0.5 * (min(p.z for p in tail_tyre_pts) + max(p.z for p in tail_tyre_pts)) + tsquat,
    ))
    tail_strut_mesh = make_mesh_from_islands(
        "GearAssemblyTail", hw_grp["gear_tail_strut"], exterior, mats["metal_strut"],
        pivot=tail_pivot, decimate_ratio=1.0, split_angle_deg=42.0, z_shift=tsquat * 0.5,
    )
    parent_keep(tail_strut_mesh, tail_empty)

    tail_wheel_empty = empty("GearWheelTail", tail_wheel_center, exterior)
    parent_keep(tail_wheel_empty, tail_empty)
    tail_wheel_parts = [
        make_mesh_from_islands("GearTailTyre", hw_grp["gear_tail_tyre"], exterior, mats["tyre"], pivot=tail_wheel_center, decimate_ratio=0.30, split_angle_deg=45.0, z_shift=tsquat),
        make_mesh_from_islands("GearTailHub", hw_grp["gear_tail_hub"], exterior, mats["metal_hub"], pivot=tail_wheel_center, decimate_ratio=0.65, split_angle_deg=42.0, z_shift=tsquat),
    ]
    tail_wheel_mesh = join_meshes("GearTyreHubTail", tail_wheel_parts, exterior)
    parent_keep(tail_wheel_mesh, tail_wheel_empty)

    # --- Legacy fallback cockpit + DamageSmokeAnchor ---
    build_legacy_cockpit_fallback(cockpit, mats)
    empty("DamageSmokeAnchor", (0.0, 2.20, THRUST_Z + 0.04), exterior)

    # 3. Shared 4K UV atlas for every airframe-painted mesh + standard UVs for hardware.
    painted = textured_objects(collection_objects(exterior), "airframe")
    atlas_unwrap(painted, margin=0.0022)
    others = [
        obj for obj in collection_objects(exterior) + collection_objects(cockpit)
        if obj.type == "MESH" and obj not in painted
    ]
    uv_unwrap_all(others)

    # 4. Bake 2K world-space AO + 4K geometry buffers, then synthesize 4K photoreal PBR maps!
    ao_path = os.path.join(texture_dir, "fw190_camo_ao.png")
    if not fast:
        cache_dir = os.path.expanduser("~/.cache/iron-skies/agy-fw190/skin_bake")
        os.makedirs(cache_dir, exist_ok=True)
        bake_atlas_ao(painted, ao_path, size=2048)
        import shutil
        shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))

        bake_geometry_buffers(painted, cache_dir, size=4096)

        subprocess.run(
            [
                "python3",
                os.path.join(os.path.dirname(__file__), "build_fw190_skin.py"),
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
    scene["aircraft_id"] = "fw190-a8"
    scene["display_name"] = "Focke-Wulf Fw 190 A-8"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG"
    scene["model_variant"] = "Fw 190 A-8/R6 (White 4, III./JG 2, June 1944, CC0 mgg8 base)"

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = os.path.join(source_dir, "fw190-a8.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)

    glb_path = os.path.join(model_dir, "fw190-a8_lod0.glb")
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

        # Tags: 0=fuselage, 1=wing/fillet/details, 2=fabric_tail (rudder/elevators),
        #       3=spinner, 4=canopy_frame, 5=flap/aileron, 6=gear_door, 7=fin, 8=tailplane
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
            t = 3 if (base_tag == 1 and ctr.y > 3.29) else base_tag
            if base_tag == 1 and ctr.y < -3.0:
                t = 7 if abs(ctr.x) < 0.14 and ctr.z > 0.25 else 8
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
        print(f"[fw190] baked {out_npy} ({arr.shape})")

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


if __name__ == "__main__":
    main()
