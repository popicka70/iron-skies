"""Build the Bell P-39Q Airacobra exterior from CC0 bell_p-39q_airacobra__44-3887.glb.

Adapts the vetted CC0 1.0 `mgg8` ("airmuseums") Bell P-39Q Airacobra base mesh
into the Iron Skies contract (+Y nose, +X starboard, +Z up, origin at 25% MAC
CoG on the thrust line, span 10.32 m x length 9.30 m):
- Strips ALL 9 bundled materials, 9 textures, UVs, source cockpit interior junk,
  and 100% of floating 3D USAAF decal polygons (star-and-bar roundels, "3E",
  tail serial "43887", fuselage stencils) using exact palette classification.
- Levels -3.07 deg about X from nose-up ground stance to flight datum, shifts
  origin to 25% MAC CoG (Y_SHIFT = -1.280) and thrust line (Z_SHIFT = -1.813).
- Preserves tricycle landing gear (`GearMainL/R` with `GearOleoL/R` + `GearWheelL/R`
  and `GearTail` nose gear with `GearWheelTail`), adjusting oleo extension so all
  3 tyres rest dead level at Z = -1.930 m (matching Gallery apron and aircraft.json).
- Preserves all 12 mid-fuselage Allison V-1710 exhaust stacks behind the car doors,
  dorsal carburettor scoop, wing-root radiator intakes, stationary 37 mm M4 hub
  cannon barrel, 2x synchronized .50 nose gun ports/barrels, and procedural
  underwing .50 cal M2 gun pods (`|X| = 2.45 m`) matching `aircraft.json`.
- Rebuilds exact circular-nose hinged control surfaces (`AileronL/R`, `FlapL/R`,
  `ElevatorL/R`) via `hinged_surface.rebuild_trailing_surface` with sealed tucked
  coves and zero-pivot straight hinge axes, plus full-height raked `Rudder` with
  circular sternpost nose and sealed fin cove.
- Packs unified `UVMap`, bakes 4K world pos/nrm/tag + 2K Cycles AO, synthesizes
  1944 VVS Lend-Lease Guards "White 42" PBR skin (`build_p39q_skin.py`,
  Protected ADR-0015), and exports `game/assets/aircraft/p39q/model/p39q_lod0.glb`.
"""

from __future__ import annotations

import json
import math
import os
import subprocess
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aircraft_common import (  # noqa: E402
    box,
    cylinder,
    cylinder_between,
    loft,
    material,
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
DEFAULT_SRC_GLB = os.path.expanduser(
    "~/.cache/iron-skies/sketchfab-eastern-front-20261225/bell_p-39q_airacobra__44-3887.glb"
)
OUT_GLB = os.path.join(ROOT, "game/assets/aircraft/p39q/model/p39q_lod0.glb")
OUT_BLEND = os.path.join(ROOT, "art/aircraft/p39q/p39q.blend")
TEX_DIR = os.path.join(ROOT, "game/assets/aircraft/p39q/model/textures")
CACHE_DIR = os.path.expanduser("~/.cache/iron-skies/agy-p39q/skin_bake")
SKIN_SCRIPT = os.path.join(ROOT, "tools/blender/build_p39q_skin.py")

# Alignment constants (Blender frame: +Y nose, +X starboard, +Z up, origin at 25% MAC CoG & thrust line)
LEVEL_PITCH_DEG = -3.07
Y_SHIFT = -1.280
Z_SHIFT = -1.813

# Oleo static leveling adjustments so all 3 tricycle tyres touch exact Z = -1.930 m
MAIN_WHEEL_DZ = -0.080   # raw leveled bottom -1.850 -> -1.930 m
NOSE_WHEEL_DZ = +0.078   # raw leveled bottom -2.008 -> -1.930 m

# Fuselage cockpit cutout & canopy windscreen arch split stations
FUSE_CUT_FRONT_Y = 1.120
FUSE_CUT_REAR_Y = -0.250
CANOPY_ARCH_Y = 0.520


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


def decimate(o: bpy.types.Object | None, ratio: float) -> None:
    if o is None or len(o.data.polygons) < 40 or ratio >= 0.99:
        return
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    mod = o.modifiers.new("Dec", "DECIMATE")
    mod.ratio = ratio
    bpy.ops.object.modifier_apply(modifier=mod.name)
    set_smooth_shading(o)


def _ensure_box_uvs(obj: bpy.types.Object | None) -> None:
    if obj is None or obj.type != "MESH" or not obj.data.polygons:
        return
    while len(obj.data.uv_layers) > 1:
        obj.data.uv_layers.remove(obj.data.uv_layers[-1])
    if not obj.data.uv_layers:
        obj.data.uv_layers.new(name="UVMap")
    else:
        obj.data.uv_layers[0].name = "UVMap"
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


def weld_and_orient(
    o: bpy.types.Object,
    dist: float = 0.0020,
    rib_xs: tuple[float, ...] = (),
) -> None:
    """Weld split source shells, optionally strip internal spanwise bulkhead sheets, and orient outward."""
    if o is None or o.type != "MESH" or len(o.data.polygons) == 0:
        return
    bm = bmesh.new()
    bm.from_mesh(o.data)
    if rib_xs:
        bm.normal_update()
        drop_ribs = [
            f for f in bm.faces
            if abs(f.normal.x) > 0.94
            and min(abs(abs(f.calc_center_median().x) - rx) for rx in rib_xs) < 0.025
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


def bisect_split(
    src: bpy.types.Object,
    name_pos: str,
    name_neg: str,
    plane_co: tuple[float, float, float],
    plane_no: tuple[float, float, float],
    col: bpy.types.Collection,
    keep_normals_from: bpy.types.Object | None = None,
) -> tuple[bpy.types.Object, bpy.types.Object]:
    """Exact geometric plane bisection splitting `src` into (+normal, -normal) halves."""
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


def split_islands_by_pred(
    src: bpy.types.Object,
    col: bpy.types.Collection,
    classifier,
) -> dict[str, list[bpy.types.Object]]:
    """Separate `src` into loose islands and bucket them by `classifier(mn, mx, n_tris)`."""
    bpy.ops.object.select_all(action="DESELECT")
    src.select_set(True)
    bpy.context.view_layer.objects.active = src
    prefix = src.name
    bpy.ops.mesh.separate(type="LOOSE")
    parts = [o for o in bpy.data.objects if o.type == "MESH" and (o is src or o.name.startswith(prefix + "."))]
    buckets: dict[str, list[bpy.types.Object]] = {}
    for o in parts:
        mn, mx = obj_bbox(o)
        key = classifier(mn, mx, len(o.data.polygons))
        if key is None:
            bpy.data.objects.remove(o, do_unlink=True)
        else:
            for c in list(o.users_collection):
                c.objects.unlink(o)
            col.objects.link(o)
            buckets.setdefault(key, []).append(o)
    return buckets


def extract_palette_buckets(o4: bpy.types.Object, col: bpy.types.Collection) -> dict[str, bpy.types.Object]:
    """Classify every polygon of mgg8 `Object_4` by its exact palette RGB and spatial region,
    dropping 100% of floating 3D USAAF decals, stencils, serial numbers, and source cockpit junk.
    """
    pal_img = None
    if o4.data.materials and o4.data.materials[0] and o4.data.materials[0].use_nodes:
        for nd in o4.data.materials[0].node_tree.nodes:
            if nd.type == "TEX_IMAGE" and nd.image is not None:
                pal_img = nd.image
                break
    if pal_img is None:
        raise RuntimeError("Object_4 missing PaletteMaterial001 image for decal stripping")

    w_img, h_img = pal_img.size
    px = np.empty(w_img * h_img * 4, dtype=np.float32)
    pal_img.pixels.foreach_get(px)
    # Blender image pixels are bottom-to-top (v=0 at bottom); glTF TEXCOORD_0 v is flipped in Blender UVs
    # so uv.y maps directly to row int(uv.y * (h - 1)) in Blender's bottom-up image array!
    pal_rgba = (px.reshape((h_img, w_img, 4))[:, :, :3] * 255.0).round().astype(np.int32)

    uv_layer = o4.data.uv_layers[0].data
    verts = o4.data.vertices
    loops = o4.data.loops

    def match_rgb(rgb: tuple[int, int, int], target: tuple[int, int, int], tol: int = 3) -> bool:
        return abs(rgb[0] - target[0]) <= tol and abs(rgb[1] - target[1]) <= tol and abs(rgb[2] - target[2]) <= tol

    # Bucket polygon indices directly into clean semantic groups
    poly_groups: dict[str, list[int]] = {}
    dropped_decals = 0
    dropped_cockpit = 0

    for poly in o4.data.polygons:
        li0 = poly.loop_indices[0]
        u, v = uv_layer[li0].uv
        ix = min(w_img - 1, max(0, int((u % 1.0) * w_img)))
        iy = min(h_img - 1, max(0, int((v % 1.0) * h_img)))
        rgb = (int(pal_rgba[iy, ix, 0]), int(pal_rgba[iy, ix, 1]), int(pal_rgba[iy, ix, 2]))

        # Polygon centroid in leveled Iron Skies coordinates
        c = poly.center

        # 1. STRIP 100% of USAAF 3D decal polygons (blue/white stars-and-bars, "3E", red/white stencils)
        if (
            match_rgb(rgb, (31, 49, 113))      # USAAF insignia blue
            or match_rgb(rgb, (243, 237, 231)) # USAAF insignia white & "3E"
            or match_rgb(rgb, (236, 239, 236)) # White fuselage stencils
            or match_rgb(rgb, (199, 40, 31))   # Red nose/cockpit stencil markings
        ):
            dropped_decals += 1
            continue

        # 2. Yellow: keep prop blade tips (y > 2.8), STRIP yellow tail serial "43887" (y <= 2.8)
        if match_rgb(rgb, (241, 183, 30)):
            if c.y > 2.80:
                poly_groups.setdefault("prop_tips", []).append(poly.index)
            else:
                dropped_decals += 1
            continue

        # 3. STRIP source cockpit interior junk (dials, seat, armour slab, interior green cabin floor/seat)
        if (
            match_rgb(rgb, (216, 215, 207))
            or match_rgb(rgb, (78, 46, 38))
            or match_rgb(rgb, (51, 57, 61))
        ):
            dropped_cockpit += 1
            continue
        if match_rgb(rgb, (104, 110, 79)):
            if abs(c.x) < 0.60:
                dropped_cockpit += 1
            else:
                # Inner wing wheel-well bay cover plates (|X| = 1.84..2.59)
                poly_groups.setdefault("gear_well_plates", []).append(poly.index)
            continue

        # 4. Spinner & 37 mm hub cannon nose cone (RGB 95, 92, 68)
        if match_rgb(rgb, (95, 92, 68)):
            if c.y >= 3.372:
                poly_groups.setdefault("cannon_37mm", []).append(poly.index)
            else:
                poly_groups.setdefault("spinner", []).append(poly.index)
            continue

        # 5. Black (RGB 22, 21, 20): prop blades/backplate, main gear brake hoses; STRIP black stencils
        if match_rgb(rgb, (22, 21, 20)):
            if c.y > 2.80:
                poly_groups.setdefault("prop_blades", []).append(poly.index)
            elif abs(c.x) > 1.45 and c.z < -0.60:
                key = "gear_main_l_lower" if c.x < 0.0 else "gear_main_r_lower"
                poly_groups.setdefault(key, []).append(poly.index)
            else:
                dropped_decals += 1
            continue

        # 6. Rubber tyres (RGB 25, 28, 22) & wheel hubs (RGB 81, 89, 56)
        if match_rgb(rgb, (25, 28, 22)):
            if c.y > 1.80:
                poly_groups.setdefault("gear_nose_tyre", []).append(poly.index)
            else:
                key = "gear_main_l_tyre" if c.x < 0.0 else "gear_main_r_tyre"
                poly_groups.setdefault(key, []).append(poly.index)
            continue
        if match_rgb(rgb, (81, 89, 56)):
            if c.y > 1.80:
                poly_groups.setdefault("gear_nose_hub", []).append(poly.index)
            else:
                key = "gear_main_l_hub" if c.x < 0.0 else "gear_main_r_hub"
                poly_groups.setdefault(key, []).append(poly.index)
            continue

        # 7. 12x Mid-fuselage Allison exhaust stacks & shrouds
        if match_rgb(rgb, (58, 54, 48)) or match_rgb(rgb, (122, 120, 97)):
            poly_groups.setdefault("exhaust_stacks", []).append(poly.index)
            continue

        # 8. Dark bores & intakes (37 mm bore, exhaust bores, radiator & dorsal carburettor mouths)
        if match_rgb(rgb, (17, 11, 18)):
            if c.y > 3.30:
                poly_groups.setdefault("cannon_37mm", []).append(poly.index)
            else:
                poly_groups.setdefault("dark_intakes", []).append(poly.index)
            continue

        # 9. Chrome oleo pistons (RGB 225, 228, 228) & axles (RGB 184, 189, 193)
        if match_rgb(rgb, (225, 228, 228)):
            if c.y > 1.80:
                poly_groups.setdefault("gear_nose_piston", []).append(poly.index)
            else:
                key = "gear_main_l_piston" if c.x < 0.0 else "gear_main_r_piston"
                poly_groups.setdefault(key, []).append(poly.index)
            continue
        if match_rgb(rgb, (184, 189, 193), tol=5) or match_rgb(rgb, (182, 190, 198), tol=5):
            if abs(c.x) > 3.0:
                # Port wing pitot tube
                poly_groups.setdefault("hardware_metal", []).append(poly.index)
            elif c.y > 1.80:
                poly_groups.setdefault("gear_nose_lower", []).append(poly.index)
            else:
                key = "gear_main_l_lower" if c.x < 0.0 else "gear_main_r_lower"
                poly_groups.setdefault(key, []).append(poly.index)
            continue

        # 10. Silver gear struts & doors (RGB 142, 143, 147)
        if match_rgb(rgb, (142, 143, 147)):
            if c.y > 1.20 and abs(c.x) < 0.40:
                # Nose wheel bay doors
                poly_groups.setdefault("gear_nose_upper", []).append(poly.index)
            elif abs(c.x) > 1.20:
                side = "l" if c.x < 0.0 else "r"
                # Upper damper (z >= -1.16) vs lower scissor / strut / outer door
                if c.z >= -1.16 and abs(c.x) < 1.842:
                    poly_groups.setdefault(f"gear_main_{side}_upper", []).append(poly.index)
                elif abs(c.x) >= 1.842:
                    # Outer wheel fairing door stays anchored to upper leg
                    poly_groups.setdefault(f"gear_main_{side}_door", []).append(poly.index)
                else:
                    poly_groups.setdefault(f"gear_main_{side}_lower", []).append(poly.index)
            else:
                poly_groups.setdefault("hardware_metal", []).append(poly.index)
            continue

        # 11. Pitot tube (RGB 182, 190, 198)
        if match_rgb(rgb, (182, 190, 198)):
            poly_groups.setdefault("hardware_metal", []).append(poly.index)
            continue

        # 12. Car-door exterior handles (RGB 60, 58, 47)
        if match_rgb(rgb, (60, 58, 47)):
            poly_groups.setdefault("door_handles", []).append(poly.index)
            continue

        # 13. Olive Drab hardware (RGB 96, 92, 60): nose gear upper/lower, aerial mast, canopy frames
        if match_rgb(rgb, (96, 92, 60)):
            if c.y > 1.40 and c.z < -0.45:
                # Nose gear strut/fork/drag brace
                if c.z >= -1.12:
                    poly_groups.setdefault("gear_nose_upper", []).append(poly.index)
                else:
                    poly_groups.setdefault("gear_nose_lower", []).append(poly.index)
            elif c.y < -2.20 and c.z > 0.35:
                # Rear dorsal aerial mast
                poly_groups.setdefault("aerial_mast", []).append(poly.index)
            elif -1.55 < c.y < 1.25 and c.z > 0.16 and abs(c.x) < 0.42:
                # Canopy framing bars split at front windscreen arch (Y = CANOPY_ARCH_Y)
                if c.y >= CANOPY_ARCH_Y:
                    poly_groups.setdefault("ws_frame", []).append(poly.index)
                else:
                    poly_groups.setdefault("hood_frame", []).append(poly.index)
            else:
                dropped_decals += 1
            continue

        # Fallback: drop any unclassified stray decal triangles
        dropped_decals += 1

    print(
        f"[p39q] Object_4 classified: groups={ {k: len(v) for k, v in poly_groups.items()} } "
        f"dropped_decals={dropped_decals} dropped_cockpit={dropped_cockpit}"
    )

    # Extract each bucket into a clean new mesh object (with ZERO imported UVs or materials!)
    out: dict[str, bpy.types.Object] = {}
    src_verts = [v.co.copy() for v in verts]
    src_polys = [tuple(loops[li].vertex_index for li in p.loop_indices) for p in o4.data.polygons]

    for gname, pidxs in poly_groups.items():
        vmap: dict[int, int] = {}
        new_verts: list[Vector] = []
        new_faces: list[tuple[int, ...]] = []
        for pi in pidxs:
            face = []
            for vi in src_polys[pi]:
                ni = vmap.get(vi)
                if ni is None:
                    ni = len(new_verts)
                    vmap[vi] = ni
                    new_verts.append(src_verts[vi])
                face.append(ni)
            new_faces.append(tuple(face))
        me = bpy.data.meshes.new(gname)
        me.from_pydata(new_verts, [], new_faces)
        me.update()
        obj = bpy.data.objects.new(gname, me)
        col.objects.link(obj)
        set_smooth_shading(obj)
        _ensure_box_uvs(obj)
        out[gname] = obj

    return out


def translate_mesh_z(obj: bpy.types.Object | None, dz: float) -> None:
    if obj is None or obj.type != "MESH" or abs(dz) < 1e-6:
        return
    for v in obj.data.vertices:
        v.co.z += dz
    obj.data.update()


def add_hinge_nose_fairing(
    obj: bpy.types.Object,
    p0: Vector,
    p1: Vector,
    radius: float,
    segments: int = 16,
) -> None:
    """Append a capped circular cylinder along [p0, p1] so rudder/fin sternpost never gaps."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    axis = p1 - p0
    if axis.length < 1e-4:
        bm.free()
        return
    u_ax = axis.normalized()
    ref = Vector((0.0, 1.0, 0.0)) if abs(u_ax.y) < 0.9 else Vector((1.0, 0.0, 0.0))
    t1 = u_ax.cross(ref).normalized()
    t2 = u_ax.cross(t1).normalized()
    ring0, ring1 = [], []
    for i in range(segments):
        a = math.tau * i / segments
        off = (t1 * math.cos(a) + t2 * math.sin(a)) * radius
        ring0.append(bm.verts.new(p0 + off))
        ring1.append(bm.verts.new(p1 + off))
    for i in range(segments):
        j = (i + 1) % segments
        f = bm.faces.new((ring0[i], ring0[j], ring1[j], ring1[i]))
        f.smooth = True
    bm.faces.new(tuple(reversed(ring0)))
    bm.faces.new(tuple(ring1))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def build_p39q_armament(
    mats: dict[str, bpy.types.Material],
    col: bpy.types.Collection,
    cannon_tip_obj: bpy.types.Object | None,
) -> tuple[list[bpy.types.Object], list[bpy.types.Object], dict]:
    """Build P-39Q-15 armament:
    - Stationary 37 mm M4 hub cannon barrel protruding through spinner tip to Y = +3.495 m
    - 2x synchronized .50 cal M2 nose gun barrels & blast troughs at X = +-0.165 m, Y = +2.680 m
    - 2x underwing .50 cal M2 streamlined gun pods at X = +-2.450 m (painted skin + gunmetal barrels)

    Returns `(painted_pod_fairings, gunmetal_barrels_and_troughs, muzzle_report_body)`.
    """
    pod_fairings: list[bpy.types.Object] = []
    gun_parts: list[bpy.types.Object] = []

    # 1. Stationary 37 mm M4 hub cannon barrel (protrudes through hollow spinner hub, does NOT spin)
    if cannon_tip_obj is not None:
        gun_parts.append(cannon_tip_obj)
    gun_parts.append(
        cylinder_between(
            "Cannon37mmTube", (0.0, 3.050, 0.0), (0.0, 3.495, 0.0),
            0.031, col, mats["gun_metal"], vertices=18,
        )
    )
    gun_parts.append(
        cylinder(
            "Cannon37mmCollar", (0.0, 3.475, 0.0), 0.036, 0.038,
            col, mats["gun_metal"], axis=(0.0, 1.0, 0.0), vertices=18,
        )
    )
    gun_parts.append(
        cylinder(
            "Cannon37mmBore", (0.0, 3.494, 0.0), 0.020, 0.012,
            col, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=16,
        )
    )

    # 2. 2x synchronized .50 cal M2 nose guns (upper cowling blast troughs & protruding barrels)
    # Measured cowling surface at X = +-0.165: Y=2.20 Z=+0.435, Y=2.60 Z=+0.371, Y=2.70 Z=+0.339
    nose_gun_x = 0.165
    nose_gun_z = 0.348
    nose_muzzle_y = 2.680
    for s, lbl in ((-1.0, "L"), (1.0, "R")):
        gx = s * nose_gun_x
        # Blast trough recess & fairing sleeve along upper nose cowling
        gun_parts.append(
            cylinder_between(
                f"NoseGunSleeve{lbl}", (gx, 1.98, nose_gun_z + 0.022), (gx, 2.52, nose_gun_z + 0.004),
                0.024, col, mats["dark"], vertices=12,
            )
        )
        gun_parts.append(
            cylinder_between(
                f"NoseGunBarrel{lbl}", (gx, 2.15, nose_gun_z), (gx, nose_muzzle_y, nose_gun_z),
                0.015, col, mats["gun_metal"], vertices=14,
            )
        )
        gun_parts.append(
            cylinder(
                f"NoseGunMuzzle{lbl}", (gx, nose_muzzle_y - 0.002, nose_gun_z),
                0.008, 0.008, col, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=10,
            )
        )

    # 3. 2x Underwing .50 cal M2 streamlined gun pods (Bell P-39Q-15 standard at |X| = 2.450 m)
    # Wing underside at |X|=2.450 is Z_bot = -0.655 (Y = -0.30..+0.25), LE at Y = +0.52 (Z = -0.53)
    pod_x = 2.450
    pod_z = -0.735
    pod_muzzle_y = 0.880
    # Streamlined lofted pod shell (Y = -0.82 tail cone -> +0.44 blunt nose, tucked flush into wing bottom)
    pod_stations = (
        (-0.82, 0.012, 0.010, -0.640),
        (-0.62, 0.048, 0.044, -0.675),
        (-0.35, 0.088, 0.082, -0.718),
        (-0.05, 0.102, 0.092, -0.730),
        (0.24,  0.096, 0.086, -0.732),
        (0.42,  0.070, 0.064, -0.735),
        (0.50,  0.032, 0.032, -0.735),
    )
    n_seg = 18
    for s, lbl in ((-1.0, "L"), (1.0, "R")):
        px = s * pod_x
        rings = []
        for py, rx, rz, zc in pod_stations:
            ring = []
            for k in range(n_seg):
                a = math.tau * k / n_seg
                # Flatten top slightly so pod mates solidly into lower wing skin
                dz_p = rz * math.sin(a)
                if dz_p > 0.0:
                    dz_p = min(dz_p, (-0.615) - zc)
                ring.append((px + rx * math.cos(a), py, zc + dz_p))
            rings.append(ring)
        pod_obj = loft(
            f"WingGunPod{lbl}", rings, col, mats["airframe"],
            cap_start=True, cap_end=True, smooth=True, split_angle_deg=42.0,
        )
        # Ensure outward normals on pod
        bm_p = bmesh.new()
        bm_p.from_mesh(pod_obj.data)
        bmesh.ops.recalc_face_normals(bm_p, faces=bm_p.faces)
        bm_p.to_mesh(pod_obj.data)
        bm_p.free()
        pod_obj.data.update()
        pod_fairings.append(pod_obj)

        # Cooling jacket + .50 M2 heavy barrel protruding cleanly ahead of pod nose
        gun_parts.append(
            cylinder_between(
                f"WingPodJacket{lbl}", (px, 0.44, pod_z), (px, 0.66, pod_z),
                0.025, col, mats["gun_metal"], vertices=14,
            )
        )
        gun_parts.append(
            cylinder_between(
                f"WingPodBarrel{lbl}", (px, 0.64, pod_z), (px, pod_muzzle_y, pod_z),
                0.015, col, mats["gun_metal"], vertices=14,
            )
        )
        gun_parts.append(
            cylinder(
                f"WingPodMuzzle{lbl}", (px, pod_muzzle_y - 0.002, pod_z),
                0.008, 0.008, col, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=10,
            )
        )
        # Ventral shell chute stub
        gun_parts.append(
            box(f"WingPodChute{lbl}", (px, -0.02, pod_z - 0.088), (0.045, 0.090, 0.022), col, mats["dark"])
        )

    # Convert Blender (x, y, z) -> Sim Body (x_fwd = y, y_right = x, z_down = -z)
    muzzle_report = {
        "cannon_37mm": [round(3.495, 4), 0.0, 0.0],
        "nose_50_L": [round(nose_muzzle_y, 4), round(-nose_gun_x, 4), round(-nose_gun_z, 4)],
        "nose_50_R": [round(nose_muzzle_y, 4), round(+nose_gun_x, 4), round(-nose_gun_z, 4)],
        "pod_50_L": [round(pod_muzzle_y, 4), round(-pod_x, 4), round(-pod_z, 4)],
        "pod_50_R": [round(pod_muzzle_y, 4), round(+pod_x, 4), round(-pod_z, 4)],
    }
    return pod_fairings, gun_parts, muzzle_report


def build_exterior_cockpit_legacy(
    mats: dict[str, bpy.types.Material],
    col: bpy.types.Collection,
) -> bpy.types.Object:
    """Exterior Bell P-39Q cockpit tub, Allison rear firewall, N-3B sight & seated 1944 VVS pilot."""
    parts = [
        # Compact cockpit tub tucked strictly inside FuselageCenter (|X| <= 0.28, Y in [-0.20, +0.90])
        box("ExtCockpitFloor", (0.0, 0.36, -0.10), (0.50, 1.04, 0.04), col, mats["interior"]),
        box("ExtCockpitWallL", (-0.26, 0.36, 0.14), (0.03, 1.04, 0.44), col, mats["interior"]),
        box("ExtCockpitWallR", (0.26, 0.36, 0.14), (0.03, 1.04, 0.44), col, mats["interior"]),
        box("ExtEngineFirewall", (0.0, -0.18, 0.25), (0.52, 0.05, 0.72), col, mats["interior"]),
        box("ExtFrontBulkhead", (0.0, 0.88, 0.16), (0.50, 0.04, 0.50), col, mats["interior"]),
        box("ExtCoaming", (0.0, 0.82, 0.47), (0.48, 0.18, 0.05), col, mats["cockpit_dark"],
            rotation=(math.radians(-8.0), 0.0, 0.0)),
        box("ExtPanel", (0.0, 0.78, 0.31), (0.46, 0.04, 0.30), col, mats["cockpit_dark"],
            rotation=(math.radians(-8.0), 0.0, 0.0)),
        box("ExtSeatPan", (0.0, 0.10, 0.02), (0.36, 0.32, 0.05), col, mats["interior"]),
        box("ExtSeatBack", (0.0, -0.06, 0.26), (0.36, 0.04, 0.44), col, mats["interior"],
            rotation=(math.radians(8.0), 0.0, 0.0)),
        box("ExtHeadArmour", (0.0, -0.12, 0.42), (0.34, 0.028, 0.54), col, mats["cockpit_dark"]),
        box("ExtSightBody", (0.0, 0.72, 0.54), (0.075, 0.10, 0.06), col, mats["cockpit_dark"]),
        box("ExtSightGlass", (0.0, 0.68, 0.62), (0.080, 0.008, 0.072), col, mats["glass"],
            rotation=(math.radians(38.0), 0.0, 0.0)),
        cylinder_between("ExtStick", (0.0, 0.48, -0.06), (0.0, 0.44, 0.28), 0.017, col, mats["cockpit_dark"], vertices=10),
    ]
    # Seated 1944 VVS Lend-Lease Pilot (crown Z = +0.765 cleanly below canopy roof Z = +0.878)
    parts.append(tube_from_points("PilotTorso", [
        (0.0, 0.08, 0.08),
        (0.0, 0.07, 0.28),
        (0.0, 0.06, 0.47),
    ], 0.125, col, mats["pilot_suit"], resolution=1))
    parts.append(box("PilotShoulders", (0.0, 0.06, 0.45), (0.32, 0.14, 0.10), col, mats["pilot_suit"]))
    for s in (-1.0, 1.0):
        parts.append(box(f"PilotHarness_{s:+.0f}", (s * 0.076, 0.15, 0.34),
                         (0.032, 0.020, 0.28), col, mats["harness"], rotation=(math.radians(-6.0), 0.0, 0.0)))
        parts.append(cylinder_between(f"PilotThigh_{s:+.0f}", (s * 0.088, 0.12, 0.08),
                                      (s * 0.095, 0.38, 0.06), 0.055, col, mats["pilot_suit"], vertices=10))
        parts.append(cylinder_between(f"PilotShin_{s:+.0f}", (s * 0.095, 0.38, 0.06),
                                      (s * 0.095, 0.64, -0.04), 0.044, col, mats["pilot_suit"], vertices=10))
    parts.append(cylinder_between("PilotArmR_Up", (0.15, 0.08, 0.44), (0.13, 0.26, 0.29), 0.040, col, mats["pilot_suit"], vertices=10))
    parts.append(cylinder_between("PilotArmR_Fo", (0.13, 0.26, 0.29), (0.02, 0.44, 0.28), 0.034, col, mats["pilot_suit"], vertices=10))
    parts.append(cylinder("PilotGloveR", (0.01, 0.44, 0.28), 0.031, 0.060, col, mats["leather"], axis=(0.0, 1.0, 0.0), vertices=10))
    parts.append(cylinder_between("PilotArmL_Up", (-0.15, 0.08, 0.44), (-0.19, 0.26, 0.30), 0.040, col, mats["pilot_suit"], vertices=10))
    parts.append(cylinder_between("PilotArmL_Fo", (-0.19, 0.26, 0.30), (-0.21, 0.50, 0.32), 0.034, col, mats["pilot_suit"], vertices=10))
    parts.append(cylinder("PilotGloveL", (-0.21, 0.50, 0.32), 0.031, 0.060, col, mats["leather"], axis=(0.0, 1.0, 0.0), vertices=10))
    parts.append(cylinder("PilotScarf", (0.0, 0.07, 0.53), 0.072, 0.048, col, mats["pilot_scarf"], axis=(0.0, 0.0, 1.0), vertices=14))
    parts.append(cylinder("PilotNeck", (0.0, 0.08, 0.57), 0.048, 0.052, col, mats["pilot_skin"], axis=(0.0, 0.0, 1.0), vertices=12))
    head_rings = []
    for hz, rx, ry in (
        (0.580, 0.066, 0.078), (0.622, 0.088, 0.100), (0.670, 0.092, 0.106),
        (0.714, 0.082, 0.096), (0.746, 0.052, 0.062), (0.758, 0.018, 0.022),
    ):
        head_rings.append([(rx * math.cos(a), 0.13 + ry * math.sin(a), hz)
                           for a in (math.tau * i / 16 for i in range(16))])
    parts.append(loft("PilotHelmet", head_rings, col, mats["leather"], cap_start=True, cap_end=True, split_angle_deg=45.0))
    for s in (-1.0, 1.0):
        parts.append(cylinder(f"PilotGoggle_{s:+.0f}", (s * 0.028, 0.228, 0.685),
                              0.019, 0.020, col, mats["cockpit_dark"], axis=(0.0, 1.0, 0.0), vertices=12))
    out = join_objects(parts, "CanopyFrameLegacy", col)
    uv_unwrap_all([out])
    return out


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
        for dy_probe in (0.0, 0.030, 0.070):
            hi = hbvh.ray_cast(Vector((wp.x, wp.y + dy_probe, wp.z + 1.5)), Vector((0.0, 0.0, -1.0)), 3.0)[0]
            lo = hbvh.ray_cast(Vector((wp.x, wp.y + dy_probe, wp.z - 1.5)), Vector((0.0, 0.0, 1.0)), 3.0)[0]
            if hi is not None and lo is not None:
                break
        if hi is not None and lo is not None and hi.z > lo.z + 2.0 * inset:
            new_z = max(lo.z + inset, min(hi.z - inset, wp.z))
            if new_z != wp.z:
                wp.z = new_z
                v.co = mwi_c @ wp
    cove.data.update()


def main() -> None:
    fast = os.environ.get("AIRCRAFT_FAST") == "1"
    src_glb = os.environ.get("P39Q_SRC_GLB", DEFAULT_SRC_GLB)
    if not os.path.exists(src_glb):
        raise FileNotFoundError(f"Source P-39Q GLB not found: {src_glb}")

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=src_glb)

    # Rotate 180 deg Z (nose -Y -> +Y), level -3.07 deg about X, shift CoG to (0, 0, 0) & thrust line Z=0
    rot_z = Matrix.Rotation(math.pi, 4, "Z")
    rot_x = Matrix.Rotation(math.radians(LEVEL_PITCH_DEG), 4, "X")
    base_xform = Matrix.Translation((0.0, Y_SHIFT, Z_SHIFT)) @ rot_x @ rot_z

    meshes = [o for o in list(bpy.data.objects) if o.type == "MESH"]
    by_name = {o.name: o for o in meshes}

    for o in meshes:
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = Matrix.Identity(4)
        o.data.transform(base_xform @ mw)
        o.data.update()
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

    # 1. Extract Object_4 hardware via palette RGB BEFORE stripping all imported materials & images!
    hw = extract_palette_buckets(by_name["Object_4"], col_ext)
    bpy.data.objects.remove(by_name["Object_4"], do_unlink=True)
    # Remove source internal armour/gunsight (Object_13) — hero cockpit builds exact ArmourPane + N-3B!
    if "Object_13" in by_name:
        bpy.data.objects.remove(by_name["Object_13"], do_unlink=True)

    # Strip ALL remaining imported third-party materials, UVs, and images completely!
    for o in list(bpy.data.objects):
        if o.type == "MESH":
            o.data.materials.clear()
            while o.data.uv_layers:
                o.data.uv_layers.remove(o.data.uv_layers[-1])
    for m in list(bpy.data.materials):
        bpy.data.materials.remove(m, do_unlink=True)
    for img in list(bpy.data.images):
        bpy.data.images.remove(img, do_unlink=True)

    mats = create_common_materials(TEX_DIR, "p39q", load_airframe=False)
    mats["tip_yellow"] = material("tip_yellow", (0.72, 0.44, 0.035), roughness=0.42, metallic=0.02)
    mats["interior"] = material("interior", (0.10, 0.14, 0.082), roughness=0.72, metallic=0.06)
    mats["leather"] = material("leather", (0.072, 0.032, 0.018), roughness=0.66, metallic=0.02)
    mats["harness"] = material("harness", (0.24, 0.21, 0.12), roughness=0.88, metallic=0.0)
    mats["pilot_suit"] = material("pilot_suit", (0.095, 0.105, 0.072), roughness=0.86, metallic=0.0)
    mats["pilot_skin"] = material("pilot_skin", (0.42, 0.27, 0.20), roughness=0.62, metallic=0.0)
    mats["pilot_scarf"] = material("pilot_scarf", (0.72, 0.70, 0.64), roughness=0.74, metallic=0.0)

    # 2. Separate Object_6 (top), Object_7 (bottom), and Object_9 (sides) into semantic airframe shells!
    def classify_top_bot(mn: Vector, mx: Vector, n_tris: int) -> str | None:
        # Drop thin internal bulkhead rib caps (dx < 0.005)
        if (mx.x - mn.x) < 0.005:
            return None
        # Drop tiny nose/tail end-discs on Object_6 if vertical
        if (mx.y - mn.y) < 0.005:
            return None
        # Dorsal carburettor scoop (Y in [-2.75, -1.40], Z > 0.38, |X| < 0.16)
        if mn.z > 0.38 and mx.y < -1.40 and mn.y > -2.76 and max(abs(mn.x), abs(mx.x)) < 0.16:
            return "scoop"
        # Tailplane + elevators (Y < -4.00, Z > 0.15)
        if mx.y < -4.00 and mn.z > 0.15:
            return "tail"
        # Fuselage top/bottom deck (|X| < 0.34, spanning fuselage length)
        if max(abs(mn.x), abs(mx.x)) < 0.34 and (mx.y - mn.y) > 1.50:
            return "fuse"
        # Wing + root fillet + flaps + ailerons + tips
        return "wing"

    b6 = split_islands_by_pred(by_name["Object_6"], col_ext, classify_top_bot)
    b7 = split_islands_by_pred(by_name["Object_7"], col_ext, classify_top_bot)

    def classify_side(mn: Vector, mx: Vector, n_tris: int) -> str | None:
        if mn.z > 0.38 and mx.y < -1.40 and mn.y > -2.76 and max(abs(mn.x), abs(mx.x)) < 0.18:
            return "scoop"
        if mx.y < -4.88 and mn.y < -5.30:
            return "rudder"
        if mx.y < -3.70 and mn.z > 0.32:
            return "fin"
        if mx.y < -4.80 and max(abs(mn.x), abs(mx.x)) < 0.08:
            # Small rudder/fin gap caps -> drop (rebuilt cleanly with circular sternpost!)
            return None
        if mx.y < 0.05 and mn.y > -0.25 and mn.z < -0.75 and n_tris <= 6:
            # Tiny radiator side-wall tabs -> keep on wing
            return "wing"
        return "fuse"

    b9 = split_islands_by_pred(by_name["Object_9"], col_ext, classify_side)

    # 3. Build uncut WingEnv & TailEnv BEFORE decimation so hinge ray-casts are sub-millimetre exact!
    wing_raw_parts = b6.get("wing", []) + b7.get("wing", []) + b9.get("wing", [])
    tail_raw_parts = b6.get("tail", []) + b7.get("tail", [])
    fuse_raw_parts = b6.get("fuse", []) + b7.get("fuse", []) + b9.get("fuse", [])
    scoop_raw_parts = b6.get("scoop", []) + b7.get("scoop", []) + b9.get("scoop", [])
    fin_raw_parts = b9.get("fin", [])
    rudder_raw_parts = b9.get("rudder", [])

    wing_full = join_objects(wing_raw_parts, "WingFull", col_ext)
    weld_and_orient(wing_full, dist=0.0020, rib_xs=(0.0, 0.860, 0.866, 2.944, 2.950, 3.050, 3.056, 4.844, 4.850))
    wing_env = duplicate_mesh(wing_full, "WingEnv", col_env)

    tail_full = join_objects(tail_raw_parts, "TailFull", col_ext)
    weld_and_orient(tail_full, dist=0.0020, rib_xs=(0.0, 0.210, 0.220, 1.740, 1.750))
    tail_env = duplicate_mesh(tail_full, "TailEnv", col_env)

    # Decimate wing & tailplane cleanly (hits ~51k LOD0 while keeping razor-sharp wingtips & curves)
    decimate(wing_full, 0.32)
    decimate(tail_full, 0.40)

    # Split wing & tailplane into L/R before swept bisection so left/right cuts never clip opposite half
    wing_r, wing_l = bisect_split(wing_full, "WingR", "WingL", (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), col_ext)
    stab_r, stab_l = bisect_split(tail_full, "StabR", "StabL", (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), col_ext)
    bpy.data.objects.remove(wing_full, do_unlink=True)
    bpy.data.objects.remove(tail_full, do_unlink=True)

    # 3a. Ailerons (|X| = 3.06..4.84 m, keeping fixed rounded wingtips outboard!)
    ail_hy_r_l, ail_hy_t_l = chord_fraction_hinge([wing_env], -1.0, 3.06, 4.84, 0.72, y_probe=-0.10)
    ail_hy_r_r, ail_hy_t_r = chord_fraction_hinge([wing_env], +1.0, 3.06, 4.84, 0.72, y_probe=-0.10)
    ail_hy_root = 0.5 * (ail_hy_r_l + ail_hy_r_r)
    ail_hy_tip = 0.5 * (ail_hy_t_l + ail_hy_t_r)
    surf_ail_l = rebuild_trailing_surface(
        "AileronL", -1.0, 3.06, 4.84, ail_hy_root, ail_hy_tip,
        [wing_l], [wing_env], col_ext, mats["airframe"],
        gap=0.008, end_gap=0.010, n_span=14, n_chord=8, te_fit_degree=None,
    )
    surf_ail_r = rebuild_trailing_surface(
        "AileronR", +1.0, 3.06, 4.84, ail_hy_root, ail_hy_tip,
        [wing_r], [wing_env], col_ext, mats["airframe"],
        gap=0.008, end_gap=0.010, n_span=14, n_chord=8, te_fit_degree=None,
    )

    # 3b. Split Trailing-Edge Flaps (|X| = 0.87..2.94 m)
    flp_hy_r_l, flp_hy_t_l = chord_fraction_hinge([wing_env], -1.0, 0.87, 2.94, 0.74, y_probe=-0.20)
    flp_hy_r_r, flp_hy_t_r = chord_fraction_hinge([wing_env], +1.0, 0.87, 2.94, 0.74, y_probe=-0.20)
    flp_hy_root = 0.5 * (flp_hy_r_l + flp_hy_r_r)
    flp_hy_tip = 0.5 * (flp_hy_t_l + flp_hy_t_r)
    surf_flp_l = rebuild_trailing_surface(
        "FlapL", -1.0, 0.87, 2.94, flp_hy_root, flp_hy_tip,
        [wing_l], [wing_env], col_ext, mats["airframe"],
        gap=0.008, end_gap=0.010, n_span=12, n_chord=8, te_fit_degree=None,
    )
    surf_flp_r = rebuild_trailing_surface(
        "FlapR", +1.0, 0.87, 2.94, flp_hy_root, flp_hy_tip,
        [wing_r], [wing_env], col_ext, mats["airframe"],
        gap=0.008, end_gap=0.010, n_span=12, n_chord=8, te_fit_degree=None,
    )

    # 3c. Elevators (|X| = 0.22..1.74 m, clearing fuselage fillet at |X| < 0.20 & keeping rounded tips)
    el_hy_r_l, el_hy_t_l = chord_fraction_hinge([tail_env], -1.0, 0.22, 1.74, 0.60, y_probe=-4.95)
    el_hy_r_r, el_hy_t_r = chord_fraction_hinge([tail_env], +1.0, 0.22, 1.74, 0.60, y_probe=-4.95)
    el_hy_root = 0.5 * (el_hy_r_l + el_hy_r_r)
    el_hy_tip = 0.5 * (el_hy_t_l + el_hy_t_r)
    surf_el_l = rebuild_trailing_surface(
        "ElevatorL", -1.0, 0.22, 1.74, el_hy_root, el_hy_tip,
        [stab_l], [tail_env], col_ext, mats["airframe"],
        gap=0.007, end_gap=0.008, n_span=10, n_chord=7, te_fit_degree=None,
    )
    surf_el_r = rebuild_trailing_surface(
        "ElevatorR", +1.0, 0.22, 1.74, el_hy_root, el_hy_tip,
        [stab_r], [tail_env], col_ext, mats["airframe"],
        gap=0.007, end_gap=0.008, n_span=10, n_chord=7, te_fit_degree=None,
    )

    for cove, host in (
        (surf_ail_l.cove, wing_l), (surf_ail_r.cove, wing_r),
        (surf_flp_l.cove, wing_l), (surf_flp_r.cove, wing_r),
        (surf_el_l.cove, stab_l), (surf_el_r.cove, stab_r),
    ):
        tuck_cove_inside_skin(cove, host, inset=0.008)

    wing_main = join_objects([wing_l, wing_r, surf_ail_l.cove, surf_ail_r.cove, surf_flp_l.cove, surf_flp_r.cove], "WingMain", col_ext)
    stab_main = join_objects([stab_l, stab_r, surf_el_l.cove, surf_el_r.cove], "Tailplane", col_ext)
    ail_l, ail_r = surf_ail_l.obj, surf_ail_r.obj
    flp_l, flp_r = surf_flp_l.obj, surf_flp_r.obj
    elev_l, elev_r = surf_el_l.obj, surf_el_r.obj

    # 4. Fuselage + Dorsal Scoop + Fin + Full-Height Raked Rudder
    fuse_all = join_objects(fuse_raw_parts, "FuseAll", col_ext)
    weld_and_orient(fuse_all, dist=0.0020)
    fuse_env = duplicate_mesh(fuse_all, "FuseEnv", col_env)
    decimate(fuse_all, 0.27)

    # Ensure strictly outward normals on fuselage shell
    bm_f = bmesh.new()
    bm_f.from_mesh(fuse_all.data)
    bm_f.normal_update()
    for f in bm_f.faces:
        c = f.calc_center_median()
        radial = Vector((c.x, 0.0, c.z + 0.15))
        if radial.length > 0.04 and f.normal.dot(radial) < -0.20:
            f.normal_flip()
    bm_f.to_mesh(fuse_all.data)
    bm_f.free()
    fuse_all.data.update()

    f_front, fuse_mid_aft = bisect_split(
        fuse_all, "FuselageFront", "FuseMidAft", (0.0, FUSE_CUT_FRONT_Y, 0.0), (0.0, 1.0, 0.0), col_ext, keep_normals_from=fuse_env
    )
    f_center, f_rear = bisect_split(
        fuse_mid_aft, "FuselageCenter", "FuselageRear", (0.0, FUSE_CUT_REAR_Y, 0.0), (0.0, 1.0, 0.0), col_ext, keep_normals_from=fuse_env
    )
    bpy.data.objects.remove(fuse_all, do_unlink=True)
    bpy.data.objects.remove(fuse_mid_aft, do_unlink=True)

    scoop_obj = join_objects(scoop_raw_parts, "DorsalScoop", col_ext)
    weld_and_orient(scoop_obj, dist=0.0020)
    decimate(scoop_obj, 0.45)

    fin_obj = join_objects(fin_raw_parts, "Fin", col_ext)
    weld_and_orient(fin_obj, dist=0.0020)
    decimate(fin_obj, 0.48)
    # Close fin sternpost cleanly along Y = -5.03
    add_hinge_nose_fairing(fin_obj, Vector((0.0, -5.04, 0.36)), Vector((0.0, -5.04, 1.48)), radius=0.036, segments=14)

    rudder_obj = join_objects(rudder_raw_parts, "Rudder", col_ext)
    weld_and_orient(rudder_obj, dist=0.0020)
    decimate(rudder_obj, 0.42)
    # Full-height Bell P-39Q rudder with subtle +3.01 deg aft-raked sternpost hinge passing through (0, -5.06, 0.60)
    rudder_rake_deg = 3.01
    rud_sin = math.sin(math.radians(rudder_rake_deg))
    rud_cos = math.cos(math.radians(rudder_rake_deg))
    rudder_axis = Vector((0.0, -rud_sin, rud_cos)).normalized()
    rudder_piv = Vector((0.0, -5.06, 0.60))
    # Circular hinge-nose fairing along lower & upper sternpost so rudder swings with zero gap
    p_rud_bot = rudder_piv + rudder_axis * (-0.80)
    p_rud_top = rudder_piv + rudder_axis * (+0.85)
    add_hinge_nose_fairing(rudder_obj, p_rud_bot, p_rud_top, radius=0.042, segments=16)
    for v in rudder_obj.data.vertices:
        v.co -= rudder_piv
    rudder_obj.location = rudder_piv
    rudder_obj.data.update()

    # Clean up temporary envelopes
    for o in list(col_env.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(col_env)

    # 5. Build P-39Q-15 Armament (37 mm hub cannon + 2x .50 nose + 2x underwing .50 gun pods!)
    pod_fairings, gun_parts, muzzle_report = build_p39q_armament(
        mats, col_ext, hw.get("cannon_37mm"),
    )

    # 6. Split Canopy Glazing (Object_11) at front windscreen arch Y = CANOPY_ARCH_Y
    can_raw = by_name["Object_11"]
    weld_and_orient(can_raw, dist=0.0010)
    # Verify outward normals on single-surface canopy glazing
    bm_c = bmesh.new()
    bm_c.from_mesh(can_raw.data)
    bm_c.normal_update()
    ref_ck = Vector((0.0, 0.20, 0.35))
    for f in bm_c.faces:
        if f.normal.dot(f.calc_center_median() - ref_ck) < 0.0:
            f.normal_flip()
    bm_c.to_mesh(can_raw.data)
    bm_c.free()
    can_raw.data.update()
    decimate(can_raw, 0.55)

    canopy_glass, canopy_hood = bisect_split(
        can_raw, "Canopy", "CanopyHoodGlass", (0.0, CANOPY_ARCH_Y, 0.0), (0.0, 1.0, 0.0), col_ext
    )
    bpy.data.objects.remove(can_raw, do_unlink=True)
    _ensure_box_uvs(canopy_glass)
    _ensure_box_uvs(canopy_hood)

    # Canopy framing bars from Object_4
    ws_frame = hw.get("ws_frame")
    hood_frame_parts = [hw.get("hood_frame"), hw.get("door_handles")]
    hood_frame = join_objects([p for p in hood_frame_parts if p is not None], "CanopyHoodFrame", col_ext)
    if ws_frame is not None:
        ws_frame.name = "WindscreenFrame"

    # 7. Tag painted airframe parts & merge static wing/tail/scoop/pods into ExteriorStatic
    set_tag_attribute(wing_main, 1)
    set_tag_attribute(stab_main, 2)
    set_tag_attribute(scoop_obj, 5)
    for pf in pod_fairings:
        set_tag_attribute(pf, 6)
    if hw.get("gear_well_plates") is not None:
        set_tag_attribute(hw["gear_well_plates"], 1)
    if hw.get("aerial_mast") is not None:
        set_tag_attribute(hw["aerial_mast"], 0)
        decimate(hw["aerial_mast"], 0.35)

    ext_static_parts = [wing_main, stab_main, scoop_obj, *pod_fairings]
    if hw.get("gear_well_plates") is not None:
        ext_static_parts.append(hw["gear_well_plates"])
    if hw.get("aerial_mast") is not None:
        ext_static_parts.append(hw["aerial_mast"])
    ext_static = join_objects(ext_static_parts, "ExteriorStatic", col_ext)

    spinner_obj = hw.get("spinner")
    if spinner_obj is not None:
        spinner_obj.name = "Spinner"
        decimate(spinner_obj, 0.55)
        set_tag_attribute(spinner_obj, 3)

    for o, t in (
        (f_front, 0), (f_center, 0), (f_rear, 0),
        (ail_l, 1), (ail_r, 1), (flp_l, 1), (flp_r, 1),
        (elev_l, 2), (elev_r, 2), (fin_obj, 7), (rudder_obj, 7),
    ):
        set_tag_attribute(o, t)
    if ws_frame is not None:
        set_tag_attribute(ws_frame, 4)
    if len(hood_frame.data.polygons) > 0:
        set_tag_attribute(hood_frame, 4)

    # 8. Pack unified UVMap, bake 4K pos/nrm/tag + 2K Cycles AO, run VVS Guards "White 42" PBR skin!
    painted = [f_front, f_center, f_rear, ext_static, fin_obj, ail_l, ail_r, flp_l, flp_r, elev_l, elev_r, rudder_obj]
    if spinner_obj is not None:
        painted.append(spinner_obj)
    if ws_frame is not None and len(ws_frame.data.polygons) > 0:
        painted.append(ws_frame)
    if len(hood_frame.data.polygons) > 0:
        painted.append(hood_frame)

    if not fast:
        pack_shared_uv_atlas(painted, margin=0.0020)
        bake_buffers_and_ao(painted, CACHE_DIR, TEX_DIR, "p39q", size=4096, ao_size=2048, ao_samples=24)
        subprocess.check_call(["python3", SKIN_SCRIPT, CACHE_DIR, TEX_DIR])
        mats = create_common_materials(TEX_DIR, "p39q", load_airframe=True)
        mats["tip_yellow"] = material("tip_yellow", (0.72, 0.44, 0.035), roughness=0.42, metallic=0.02)
        mats["interior"] = material("interior", (0.10, 0.14, 0.082), roughness=0.72, metallic=0.06)
        mats["leather"] = material("leather", (0.072, 0.032, 0.018), roughness=0.66, metallic=0.02)
        mats["harness"] = material("harness", (0.24, 0.21, 0.12), roughness=0.88, metallic=0.0)
        mats["pilot_suit"] = material("pilot_suit", (0.095, 0.105, 0.072), roughness=0.86, metallic=0.0)
        mats["pilot_skin"] = material("pilot_skin", (0.42, 0.27, 0.20), roughness=0.62, metallic=0.0)
        mats["pilot_scarf"] = material("pilot_scarf", (0.72, 0.70, 0.64), roughness=0.74, metallic=0.0)
    else:
        for o in painted:
            _ensure_box_uvs(o)

    for o in painted:
        apply_material(o, mats["airframe"])

    apply_material(canopy_glass, mats["glass"])
    apply_material(canopy_hood, mats["glass"])

    # Assign hardware materials
    if hw.get("exhaust_stacks") is not None:
        ex_obj = hw["exhaust_stacks"]
        ex_obj.name = "ExhaustStacks"
        apply_material(ex_obj, mats["hot_steel"])
    if hw.get("dark_intakes") is not None:
        dk_obj = hw["dark_intakes"]
        dk_obj.name = "IntakesAndBores"
        apply_material(dk_obj, mats["exhaust_bore"])
    if hw.get("hardware_metal") is not None:
        pt_obj = hw["hardware_metal"]
        pt_obj.name = "PitotTube"
        apply_material(pt_obj, mats["metal_strut"])

    # Gunmetal armament (37 mm hub cannon + 2x .50 nose + 2x .50 underwing barrels)
    gun_metal_objs = [o for o in gun_parts if o is not None]
    for o in gun_metal_objs:
        _ensure_box_uvs(o)
    if gun_metal_objs:
        # Keep individual material assignments (gun_metal / exhaust_bore / dark) intact by joining!
        guns_all = join_objects(gun_metal_objs, "ExteriorHardware", col_ext)
        _ensure_box_uvs(guns_all)

    # Navigation light lenses (Object_15 starboard green, Object_17 port red, Object_19 tail white)
    for src_nm, dst_nm, mkey in (
        ("Object_15", "NavLightStarboard", "starboard_lens"),
        ("Object_17", "NavLightPort", "port_lens"),
        ("Object_19", "NavLightTail", "tail_lens"),
    ):
        o = by_name.get(src_nm)
        if o is not None:
            o.name = dst_nm
            for c in list(o.users_collection):
                c.objects.unlink(o)
            col_ext.objects.link(o)
            apply_material(o, mats[mkey])
            _ensure_box_uvs(o)

    # 9. Propeller Hierarchy (`Propeller` empty at thrust axis Y = +3.065, Z = 0.0)
    prop_piv = Vector((0.0, 3.065, 0.0))
    prop_emp = empty_node("Propeller", prop_piv, col_ext)
    if spinner_obj is not None:
        repivot_and_parent(spinner_obj, prop_piv, prop_emp)

    blade_objs = []
    if hw.get("prop_blades") is not None:
        pb = hw["prop_blades"]
        decimate(pb, 0.34)
        apply_material(pb, mats["prop_blade"])
        _ensure_box_uvs(pb)
        blade_objs.append(pb)
    if hw.get("prop_tips") is not None:
        pt = hw["prop_tips"]
        decimate(pt, 0.34)
        apply_material(pt, mats["tip_yellow"])
        _ensure_box_uvs(pt)
        blade_objs.append(pt)
    if blade_objs:
        prop_blades = join_objects(blade_objs, "PropellerBlades", col_ext)
        repivot_and_parent(prop_blades, prop_piv, prop_emp)

    # 10. Canopy Hood Hierarchy (Canopy = front curved windscreen; CanopyHood = car doors + rear glazing)
    hood_piv = obj_center(canopy_hood) if len(canopy_hood.data.vertices) else Vector((0.0, -0.20, 0.55))
    ch_emp = empty_node("CanopyHood", hood_piv, col_ext)
    repivot_and_parent(canopy_hood, hood_piv, ch_emp)
    if len(hood_frame.data.polygons) > 0:
        repivot_and_parent(hood_frame, hood_piv, ch_emp)
    else:
        empty_node("CanopyHoodFrame", hood_piv, col_ext, parent=ch_emp)
    if ws_frame is None:
        empty_node("WindscreenFrame", (0.0, 0.85, 0.55), col_ext)

    # 11. Tricycle Landing Gear (`GearMainL/R` & `GearTail` nose gear — all 3 tyres dead level at Z = -1.930 m!)
    wheel_report = {}
    for side, s_lbl, sx in (("l", "L", -1.666), ("r", "R", +1.666)):
        tyre = hw.get(f"gear_main_{side}_tyre")
        hub = hw.get(f"gear_main_{side}_hub")
        upper = hw.get(f"gear_main_{side}_upper")
        door = hw.get(f"gear_main_{side}_door")
        piston = hw.get(f"gear_main_{side}_piston")
        lower = hw.get(f"gear_main_{side}_lower")

        # Extend lower main gear assembly slightly downward (MAIN_WHEEL_DZ = -0.080 m) to Z_bottom = -1.930 m
        for o in (tyre, hub, piston, lower):
            translate_mesh_z(o, MAIN_WHEEL_DZ)

        for o, mkey, dec_r in (
            (tyre, "tyre", 0.36),
            (hub, "metal_hub", 0.65),
            (upper, "metal_strut", 0.99),
            (door, "metal_strut", 0.99),
            (piston, "chrome", 0.99),
            (lower, "metal_strut", 0.99),
        ):
            if o is not None:
                if dec_r < 0.98:
                    decimate(o, dec_r)
                apply_material(o, mats[mkey])
                _ensure_box_uvs(o)

        # Bridge any 8 cm visual gap between fixed upper damper and extended lower chrome oleo piston
        if piston is not None:
            p_mn, p_mx = obj_bbox(piston)
            p_cx = 0.5 * (p_mn.x + p_mx.x)
            p_cy = 0.5 * (p_mn.y + p_mx.y)
            ext_rod = cylinder_between(
                f"MainOleoBridge{s_lbl}",
                (p_cx, p_cy, p_mx.z - 0.04),
                (p_cx, p_cy, p_mx.z + abs(MAIN_WHEEL_DZ) + 0.06),
                0.032, col_ext, mats["chrome"], vertices=14,
            )
            _ensure_box_uvs(ext_rod)
            piston = join_objects([piston, ext_rod], f"GearOleoPistonMesh{s_lbl}", col_ext)

        wh_piv = obj_center(tyre) if tyre else Vector((sx, -0.551, -1.626))
        top_piv = Vector((sx * 1.07, -0.51, -0.68))

        asm = empty_node(f"GearAssembly{s_lbl}", top_piv, col_ext)
        mg = empty_node(f"GearMain{s_lbl}", top_piv, col_ext, parent=asm)
        ol = empty_node(f"GearOleo{s_lbl}", top_piv, col_ext, parent=mg)
        pi = empty_node(f"GearOleoPiston{s_lbl}", wh_piv, col_ext, parent=ol)
        wh = empty_node(f"GearWheel{s_lbl}", wh_piv, col_ext, parent=pi)
        th = empty_node(f"GearTyreHub{s_lbl}", wh_piv, col_ext, parent=wh)

        upper_parts = [o for o in (upper, door) if o is not None]
        if upper_parts:
            up_m = join_objects(upper_parts, f"GearStrut{s_lbl}", col_ext)
            repivot_and_parent(up_m, top_piv, mg)
        lower_parts = [o for o in (piston, lower) if o is not None]
        if lower_parts:
            lo_m = join_objects(lower_parts, f"GearLower{s_lbl}", col_ext)
            repivot_and_parent(lo_m, wh_piv, pi)
        if tyre is not None:
            mn, mx = obj_bbox(tyre)
            wheel_report[f"main_{s_lbl}"] = {
                "center_B": [round(v, 4) for v in wh_piv],
                "bottom_Z": round(mn.z, 4),
                "ry": round(0.5 * (mx.y - mn.y), 4),
                "rz": round(0.5 * (mx.z - mn.z), 4),
            }
            tyre.name = f"GearTyre{s_lbl}"
            repivot_and_parent(tyre, wh_piv, th)
        if hub is not None:
            hub.name = f"GearHub{s_lbl}"
            repivot_and_parent(hub, wh_piv, th)

    # Nose tricycle leg under contract node `GearTail` + spinning `GearWheelTail`
    n_tyre = hw.get("gear_nose_tyre")
    n_hub = hw.get("gear_nose_hub")
    n_upper = hw.get("gear_nose_upper")
    n_piston = hw.get("gear_nose_piston")
    n_lower = hw.get("gear_nose_lower")

    # Telescope nose lower assembly slightly UP (NOSE_WHEEL_DZ = +0.078 m) into the 60 cm upper damper!
    for o in (n_tyre, n_hub, n_piston, n_lower):
        translate_mesh_z(o, NOSE_WHEEL_DZ)

    for o, mkey, dec_r in (
        (n_tyre, "tyre", 0.36),
        (n_hub, "metal_hub", 0.65),
        (n_upper, "metal_strut", 0.99),
        (n_piston, "chrome", 0.99),
        (n_lower, "metal_strut", 0.99),
    ):
        if o is not None:
            if dec_r < 0.98:
                decimate(o, dec_r)
            apply_material(o, mats[mkey])
            _ensure_box_uvs(o)

    nw_piv = obj_center(n_tyre) if n_tyre else Vector((0.0, 2.387, -1.716))
    nw_top = Vector((0.0, 2.15, -0.52))
    twa = empty_node("GearAssemblyTail", nw_top, col_ext)
    twm = empty_node("GearTail", nw_top, col_ext, parent=twa)
    tww = empty_node("GearWheelTail", nw_piv, col_ext, parent=twm)
    twh = empty_node("GearTyreHubTail", nw_piv, col_ext, parent=tww)

    nose_strut_parts = [o for o in (n_upper, n_piston, n_lower) if o is not None]
    if nose_strut_parts:
        ns_m = join_objects(nose_strut_parts, "GearNoseStrut", col_ext)
        repivot_and_parent(ns_m, nw_top, twm)
    if n_tyre is not None:
        mn, mx = obj_bbox(n_tyre)
        wheel_report["nose"] = {
            "center_B": [round(v, 4) for v in nw_piv],
            "bottom_Z": round(mn.z, 4),
            "ry": round(0.5 * (mx.y - mn.y), 4),
            "rz": round(0.5 * (mx.z - mn.z), 4),
        }
        n_tyre.name = "GearNoseTyre"
        repivot_and_parent(n_tyre, nw_piv, twh)
    if n_hub is not None:
        n_hub.name = "GearNoseHub"
        repivot_and_parent(n_hub, nw_piv, twh)

    # 12. Cockpit legacy fallback + seated VVS pilot + contract stubs
    build_exterior_cockpit_legacy(mats, col_ext)
    empty_node("CockpitInterior", (0.0, 0.20, 0.68), col_cock)
    empty_node("CockpitStatic", (0.0, 0.20, 0.68), col_cock)
    empty_node("DamageSmokeAnchor", (0.0, -0.55, 0.05), col_ext)
    add_fallback_floor(col_cock, mats, center=(0.0, 0.35, -0.10), size=(0.50, 0.95, 0.03))
    add_needle_stubs(col_cock, mats, origin=(0.0, 0.78, 0.34))

    # Apply transforms cleanly on unparented static meshes (preserving hinge pivots on animated surfaces!)
    # and triangulate any >4-gon faces so glTF exports MikkTSpace tangents with zero warnings.
    animated_names = {"AileronL", "AileronR", "FlapL", "FlapR", "ElevatorL", "ElevatorR", "Rudder"}
    for o in bpy.data.objects:
        if o.type == "MESH" and o.parent is None and o.name not in animated_names:
            if o.location.length > 1e-6 or o.rotation_euler[:] != (0.0, 0.0, 0.0) or o.scale[:] != (1.0, 1.0, 1.0):
                bpy.ops.object.select_all(action="DESELECT")
                o.select_set(True)
                bpy.context.view_layer.objects.active = o
                bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        if o.type == "MESH" and len(o.data.polygons) > 0:
            if any(len(p.vertices) > 4 for p in o.data.polygons):
                bm_t = bmesh.new()
                bm_t.from_mesh(o.data)
                ngons = [f for f in bm_t.faces if len(f.verts) > 4]
                if ngons:
                    bmesh.ops.triangulate(bm_t, faces=ngons)
                    bm_t.to_mesh(o.data)
                    o.data.update()
                bm_t.free()
        if o.type == "MESH" and not o.data.uv_layers:
            _ensure_box_uvs(o)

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
        "wheels": wheel_report,
        "muzzles_body": muzzle_report,
    }
    print("[p39q] KINEMATICS=" + json.dumps(kinematics_summary))

    mn_all = Vector((1e9, 1e9, 1e9))
    mx_all = Vector((-1e9, -1e9, -1e9))
    tris = 0
    for o in bpy.data.objects:
        if o.type == "MESH" and len(o.data.vertices) > 0:
            o.data.calc_loop_triangles()
            tris += len(o.data.loop_triangles)
            mn, mx = obj_bbox(o)
            for i in range(3):
                mn_all[i] = min(mn_all[i], mn[i])
                mx_all[i] = max(mx_all[i], mx[i])
    print(
        f"[p39q] tris={tris} min={tuple(round(x, 3) for x in mn_all)} "
        f"max={tuple(round(x, 3) for x in mx_all)} "
        f"size={tuple(round(mx_all[i] - mn_all[i], 3) for i in range(3))}"
    )


if __name__ == "__main__":
    main()
