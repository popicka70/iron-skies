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

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from aircraft_blueprint import Blueprint  # noqa: E402
from aircraft_common import (  # noqa: E402
    attach_occlusion,
    box,
    collection_objects,
    descendants,
    export_glb,
    gauge_needle,
    image_material,
    join_meshes,
    material,
    new_collection,
    reset_scene,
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
        "gear_door_l": [],
        "gear_door_r": [],
        "details_painted": [],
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
        # Canopy frames, windscreen frames, mirror stem & housing (z > 0.48, -0.25 < y < 0.88)
        elif (
            lo.z > 0.48
            and -0.25 <= ctr.y <= 0.88
            and abs(ctr.x) < 0.40
            and not (ctr.y < -0.35)  # exclude rear tracks & mast
        ):
            groups["canopy_frames"].append(isl)
        # Port cockpit entry door panel outline (x < -0.30, -0.2 < y < 0.3, z 0.15..0.52)
        elif ctr.x < -0.30 and -0.25 < ctr.y < 0.30 and 0.15 < ctr.z < 0.50:
            groups["cockpit_door"].append(isl)
        else:
            # Mast, cannon blisters, cannon fairings, outboard stubs, chin carb
            # intake, twin radiator baths + shutters, tailwheel fairing, nose
            # fuel cap, rear canopy tracks.
            groups["details_painted"].append(isl)

    return groups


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
        "tyre": material("tyre", (0.036, 0.035, 0.033), roughness=0.86, metallic=0.0),
        "dark": material("dark", (0.032, 0.034, 0.036), roughness=0.68, metallic=0.20),
        "rad_core": material("rad_core", (0.042, 0.040, 0.036), roughness=0.72, metallic=0.45),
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

    # --- Control surfaces with physical hinge pivots ---
    def build_hinged_surface(name: str, isls: list[dict], decimate: float, hinge_mode: str):
        all_pts = [p for isl in isls for p in isl["coords"]]
        lo = Vector((min(p.x for p in all_pts), min(p.y for p in all_pts), min(p.z for p in all_pts)))
        hi = Vector((max(p.x for p in all_pts), max(p.y for p in all_pts), max(p.z for p in all_pts)))
        if hinge_mode == "wing_le":
            # Hinge sits on the leading edge (+Y) at mid-span and mid-Z of leading edge.
            le_pts = [p for p in all_pts if p.y > hi.y - 0.12 * (hi.y - lo.y)]
            x_mid = 0.5 * (lo.x + hi.x)
            y_hinge = sum(p.y for p in le_pts) / len(le_pts)
            z_hinge = sum(p.z for p in le_pts) / len(le_pts)
            pivot = Vector((x_mid, y_hinge, z_hinge))
        elif hinge_mode == "tail_le":
            pivot = Vector((0.5 * (lo.x + hi.x), hi.y - 0.02, 0.5 * (lo.z + hi.z)))
        elif hinge_mode == "rudder":
            # Vertical rudder post near forward edge of rudder.
            pivot = Vector((0.0, hi.y - 0.04, 0.5 * (lo.z + hi.z)))
        else:
            pivot = (lo + hi) * 0.5
        return make_mesh_from_islands(
            name, isls, exterior, mats["airframe"], pivot=pivot, decimate_ratio=decimate, split_angle_deg=26.0
        )

    build_hinged_surface("FlapL", am_grp["flap_l"], 0.14, "wing_le")
    build_hinged_surface("FlapR", am_grp["flap_r"], 0.14, "wing_le")
    build_hinged_surface("AileronL", am_grp["aileron_l"], 0.14, "wing_le")
    build_hinged_surface("AileronR", am_grp["aileron_r"], 0.14, "wing_le")
    build_hinged_surface("ElevatorL", am_grp["elevator_l"], 0.14, "tail_le")
    build_hinged_surface("ElevatorR", am_grp["elevator_r"], 0.14, "tail_le")
    build_hinged_surface("Rudder", am_grp["rudder"], 0.20, "rudder")

    # --- Static painted airframe (joined into ExteriorStatic, slot 0 = airframe) ---
    static_painted = [
        make_mesh_from_islands("Wing", am_grp["wings"], exterior, mats["airframe"], decimate_ratio=0.20, split_angle_deg=28.0),
        make_mesh_from_islands("Tailplane", am_grp["tailplane"], exterior, mats["airframe"], decimate_ratio=0.13, split_angle_deg=28.0),
        make_mesh_from_islands("Fin", am_grp["fin"], exterior, mats["airframe"], decimate_ratio=0.22, split_angle_deg=32.0),
        make_mesh_from_islands("WingFillets", am_grp["fillets"], exterior, mats["airframe"], decimate_ratio=0.40, split_angle_deg=45.0),
        make_mesh_from_islands("PaintedDetails", am_grp["details_painted"], exterior, mats["airframe"], decimate_ratio=0.65, split_angle_deg=38.0),
        make_mesh_from_islands("SpinnerCone", bfp_grp["spinner_cone"], exterior, mats["airframe"], decimate_ratio=0.60, split_angle_deg=45.0),
    ]
    exterior_static = join_meshes("ExteriorStatic", static_painted, exterior)

    # --- Static unpainted exterior hardware (separate mesh so LOD1/2 keeps clean materials) ---
    hardware_parts = []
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

    # --- Propeller (EMPTY at thrust axis, child PropellerBlades with yellow tips) ---
    blade_pts = [p for isl in bfp_grp["prop_blades"] for p in isl["coords"]]
    prop_y = sum(p.y for p in blade_pts) / len(blade_pts)
    prop_pivot = Vector((0.0, prop_y, THRUST_Z))
    prop_empty = empty("Propeller", prop_pivot, exterior)
    blades = make_mesh_from_islands(
        "PropellerBlades",
        bfp_grp["prop_blades"],
        exterior,
        mats["prop_blade"],
        pivot=prop_pivot,
        decimate_ratio=0.20,
        split_angle_deg=38.0,
    )
    # Assign yellow warning tips to outer ~11 cm of each Rotol blade (r > 1.525 m).
    blades.data.materials.append(mats["tip_yellow"])
    for poly in blades.data.polygons:
        if math.hypot(poly.center.x, poly.center.z) > 1.525:
            poly.material_index = 1
    parent_keep(blades, prop_empty)

    # --- Canopy glazing (Canopy) + Exterior frames & exterior-visible cockpit (CanopyFrameLegacy) ---
    # gunsight_glass: exclude tiny internal gunsight reflector pane from outer Canopy
    outer_glass = [isl for isl in glass_islands if isl["n_faces"] > 50]
    inner_sight_glass = [isl for isl in glass_islands if isl["n_faces"] <= 50]
    make_mesh_from_islands("Canopy", outer_glass, exterior, mats["glass"], decimate_ratio=1.0, split_angle_deg=45.0)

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
        legacy_frame_parts.append(make_mesh_from_islands("ExtCockpitTub", bfp_grp["cockpit_interior_ext"], exterior, mats["interior"], decimate_ratio=0.70, split_angle_deg=45.0))
    if bfp_grp["cockpit_leather"]:
        legacy_frame_parts.append(make_mesh_from_islands("ExtCockpitSeat", bfp_grp["cockpit_leather"], exterior, mats["leather"], split_angle_deg=45.0))
    if bfp_grp["cockpit_dark"]:
        legacy_frame_parts.append(make_mesh_from_islands("ExtCockpitDark", bfp_grp["cockpit_dark"], exterior, mats["cockpit_dark"], split_angle_deg=45.0))
    if bfp_grp["cockpit_dials"]:
        legacy_frame_parts.append(make_mesh_from_islands("ExtCockpitDials", bfp_grp["cockpit_dials"], exterior, mats["gauge_face"], split_angle_deg=45.0))
    if legacy_frame_parts:
        join_meshes("CanopyFrameLegacy", legacy_frame_parts, exterior)

    # --- Landing gear: GearMainL, GearMainR, GearTail ---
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

        # Apply static oleo squat to the lower wheel/hub/axle assembly (and shorten
        # strut bottom vertices slightly) so wheels sit cleanly on the runway.
        squat = MAIN_GEAR_STATIC_SQUAT_M
        parts = []
        # Painted main gear fairing door (slot 0 = airframe for LOD/material consistency)
        if am_grp[f"gear_door_{side}"]:
            parts.append(make_mesh_from_islands(
                f"GearDoor{suffix}", am_grp[f"gear_door_{side}"], exterior, mats["airframe"], pivot=pivot, split_angle_deg=42.0
            ))
        # Tyre
        parts.append(make_mesh_from_islands(
            f"GearTyre{suffix}", bfp_grp[f"gear_main_{side}_tyre"], exterior, mats["tyre"],
            pivot=pivot, decimate_ratio=0.28, split_angle_deg=45.0, z_shift=squat,
        ))
        # Hub & spokes
        parts.append(make_mesh_from_islands(
            f"GearHub{suffix}", bfp_grp[f"gear_main_{side}_hub"], exterior, mats["metal_hub"],
            pivot=pivot, decimate_ratio=0.65, split_angle_deg=42.0, z_shift=squat,
        ))
        # Struts (compress lower end smoothly into oleo)
        strut_obj = make_mesh_from_islands(
            f"GearStrut{suffix}", strut_isls, exterior, mats["metal_strut"],
            pivot=pivot, decimate_ratio=1.0, split_angle_deg=42.0,
        )
        # Shift lower oleo vertices upward by static squat so axle meets wheel cleanly.
        for v in strut_obj.data.vertices:
            if v.co.z < -0.55:
                v.co.z += squat * min(1.0, (-0.55 - v.co.z) / 0.35)
        strut_obj.data.update()
        parts.append(strut_obj)
        # Dark brake line / torsion link
        if bfp_grp[f"gear_main_{side}_dark"]:
            dark_obj = make_mesh_from_islands(
                f"GearBrakeLine{suffix}", bfp_grp[f"gear_main_{side}_dark"], exterior, mats["dark"],
                pivot=pivot, split_angle_deg=42.0,
            )
            for v in dark_obj.data.vertices:
                if v.co.z < -0.55:
                    v.co.z += squat * min(1.0, (-0.55 - v.co.z) / 0.35)
            dark_obj.data.update()
            parts.append(dark_obj)

        assembly = join_meshes(f"GearAssembly{suffix}", parts, exterior)
        parent_keep(assembly, gear_empty)

    # Tail gear
    tail_strut_pts = [p for isl in bfp_grp["gear_tail_strut"] for p in isl["coords"]]
    tail_pivot = Vector((0.0, sum(p.y for p in tail_strut_pts) / len(tail_strut_pts), max(p.z for p in tail_strut_pts)))
    tail_empty = empty("GearTail", tail_pivot, exterior)
    tsquat = TAIL_GEAR_STATIC_SQUAT_M
    tail_parts = [
        make_mesh_from_islands("GearTailTyre", bfp_grp["gear_tail_tyre"], exterior, mats["tyre"], pivot=tail_pivot, decimate_ratio=0.25, split_angle_deg=45.0, z_shift=tsquat),
        make_mesh_from_islands("GearTailHub", bfp_grp["gear_tail_hub"], exterior, mats["metal_hub"], pivot=tail_pivot, decimate_ratio=0.60, split_angle_deg=42.0, z_shift=tsquat),
        make_mesh_from_islands("GearTailStrut", bfp_grp["gear_tail_strut"], exterior, mats["metal_strut"], pivot=tail_pivot, split_angle_deg=42.0, z_shift=tsquat * 0.5),
    ]
    tail_assembly = join_meshes("GearAssemblyTail", tail_parts, exterior)
    parent_keep(tail_assembly, tail_empty)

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
    if not fast:
        cache_dir = os.path.expanduser("~/.cache/iron-skies/agy-spitfire/skin_bake")
        os.makedirs(cache_dir, exist_ok=True)
        ao_path = os.path.join(texture_dir, "spitfire_camo_ao.png")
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
    scene["aircraft_id"] = "spitfire-mk9"
    scene["display_name"] = "Supermarine Spitfire LF Mk IX"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG"
    scene["model_variant"] = "LF Mk IXc (MK392 JE-J, May 1944, CC0 MH434 base)"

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
        elif name.startswith("CanopyFrame"):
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
