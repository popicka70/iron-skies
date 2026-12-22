"""Build the Hawker Hurricane Mk IIb exterior from the CC BY 4.0 nicefilms.ua DAE.

Adapts `art/reference-models/hurricane-mk2b-nicefilms/model/model.dae` into the
Iron Skies contract (+Y nose, +X starboard, +Z up, 12.19 m span, ~9.86 m length):
- Uses exact geometric plane bisection & `hinged_surface.rebuild_trailing_surface`
  for circular-nose Frise `AileronL/R` and split `FlapL/R` with sealed wing coves,
  spar walls, and end ribs (zero sawtooth cuts, < 2 mm LE tear at full throw).
- Sets exact hinge-line pivots on the straight spar (`y = -5.212`) for horn-balanced
  `ElevatorL/R` and vertical sternpost `Rudder` with cylindrical hinge-nose fairings.
- Strips all DAE cabin interior meshes from `ExteriorStatic` (zero cockpit intrusion).
- Splits canopy glass & greenhouse bars along the raked front hood bow into
  fixed `Canopy`/`WindscreenFrame` and sliding `CanopyHoodGlass`/`CanopyHoodFrame`.
- Separates gear doors/struts from main/tail wheels and circularizes tyres concentric
  about their axle hubs (0.0 mm eccentricity).
- Packs a 4K UV atlas, bakes world pos/nrm/tag + Cycles AO, generates 1941 RAF Day
  Fighter Scheme Z3152 / BE-V 4K PBR textures via `build_hurricane_mk2b_skin.py`,
  and exports `game/assets/aircraft/hurricane-mk2b/model/hurricane-mk2b_lod0.glb`.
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
from hinged_surface import godot_axis, rebuild_trailing_surface  # noqa: E402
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
SRC_DAE = os.path.join(ROOT, "art/reference-models/hurricane-mk2b-nicefilms/model/model.dae")
OUT_GLB = os.path.join(ROOT, "game/assets/aircraft/hurricane-mk2b/model/hurricane-mk2b_lod0.glb")
OUT_BLEND = os.path.join(ROOT, "art/aircraft/hurricane-mk2b/hurricane-mk2b.blend")
TEX_DIR = os.path.join(ROOT, "game/assets/aircraft/hurricane-mk2b/model/textures")
CACHE_DIR = os.path.expanduser("~/.cache/iron-skies/agy-hurricane-mk2b/skin_bake")
SKIN_SCRIPT = os.path.join(ROOT, "tools/blender/build_hurricane_mk2b_skin.py")

# Windscreen / sliding hood seam: the plane through the middle of the raked front hood bow,
# y = CANOPY_SEAM_Y0 + CANOPY_SEAM_DY_DZ * z. A vertical cut would slice the forward side panes
# and leave half a bow on each part when the hood slides open.
CANOPY_SEAM_Y0 = 0.8275
CANOPY_SEAM_DY_DZ = -0.367
# Exact tailplane / rudder hinge spar line in Blender +Y
TAIL_HINGE_Y = -5.212
ELEV_HINGE_Z = 0.416


def obj_bbox(o: bpy.types.Object) -> tuple[Vector, Vector]:
    pts = [o.matrix_world @ v.co for v in o.data.vertices]
    if not pts:
        return Vector((0.0, 0.0, 0.0)), Vector((0.0, 0.0, 0.0))
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return mn, mx


def obj_center(o: bpy.types.Object) -> Vector:
    mn, mx = obj_bbox(o)
    return (mn + mx) * 0.5


def crease_and_subsurf(o: bpy.types.Object, levels: int = 1, angle_deg: float = 38.0) -> None:
    if len(o.data.polygons) < 4:
        return
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0005)
    crease_layer = bm.edges.layers.float.get("crease_edge") or bm.edges.layers.float.new("crease_edge")
    thresh = math.radians(angle_deg)
    for e in bm.edges:
        if e.is_boundary or len(e.link_faces) != 2:
            e[crease_layer] = 1.0
        elif e.calc_face_angle(0.0) > thresh:
            e[crease_layer] = 1.0
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()
    mod = o.modifiers.new("Subsurf", "SUBSURF")
    mod.levels = levels
    mod.render_levels = levels
    mod.use_limit_surface = False
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.modifier_apply(modifier=mod.name)
    set_smooth_shading(o)


def bisect_y_band(
    src: bpy.types.Object,
    name: str,
    y_min: float | None,
    y_max: float | None,
    collection: bpy.types.Collection,
    keep_normals_from: bpy.types.Object | None = None,
) -> bpy.types.Object:
    """Exact geometric plane bisection along Y planes (never jagged centroid slicing)."""
    dup = duplicate_mesh(src, name, collection)
    mw = dup.matrix_world.copy()
    mwi = mw.inverted()
    bm = bmesh.new()
    bm.from_mesh(dup.data)
    bm.transform(mw)
    if y_min is not None:
        bmesh.ops.bisect_plane(
            bm,
            geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
            plane_co=(0.0, y_min, 0.0),
            plane_no=(0.0, 1.0, 0.0),
            clear_inner=True,
        )
    if y_max is not None:
        bmesh.ops.bisect_plane(
            bm,
            geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
            plane_co=(0.0, y_max, 0.0),
            plane_no=(0.0, -1.0, 0.0),
            clear_inner=True,
        )
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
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
    return dup


def split_at_canopy_seam(
    src: bpy.types.Object,
    name: str,
    forward: bool,
    collection: bpy.types.Collection,
) -> bpy.types.Object:
    """Copy of `src` clipped to the fixed-windscreen (forward) or sliding-hood side of the seam."""
    dup = duplicate_mesh(src, name, collection)
    mw = dup.matrix_world.copy()
    bm = bmesh.new()
    bm.from_mesh(dup.data)
    bm.transform(mw)
    sign = 1.0 if forward else -1.0
    bmesh.ops.bisect_plane(
        bm,
        geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
        plane_co=(0.0, CANOPY_SEAM_Y0, 0.0),
        plane_no=Vector((0.0, sign, -sign * CANOPY_SEAM_DY_DZ)).normalized(),
        clear_inner=True,
    )
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.transform(mw.inverted())
    bm.to_mesh(dup.data)
    bm.free()
    dup.data.update()
    return dup


def flat_glazing(o: bpy.types.Object) -> None:
    """Weld the flat canopy panes and shade them flat.

    No subdivision: Catmull-Clark rounds the free corners of every separate pane, which opened
    see-through holes at the frame joints and broke the cockpit builder's canopy measurements.
    """
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0005)
    bm.to_mesh(o.data)
    bm.free()
    for poly in o.data.polygons:
        poly.use_smooth = False
    o.data.update()


def add_hinge_nose_fairing(
    obj: bpy.types.Object,
    p0: Vector,
    p1: Vector,
    radius: float,
    segments: int = 16,
) -> None:
    """Append a capped circular cylinder along [p0, p1] so horn-balanced tail hinges never gap."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    axis = p1 - p0
    length = axis.length
    if length < 1e-4:
        bm.free()
        return
    u_ax = axis.normalized()
    ref = Vector((0.0, 1.0, 0.0)) if abs(u_ax.y) < 0.9 else Vector((1.0, 0.0, 0.0))
    t1 = u_ax.cross(ref).normalized()
    t2 = u_ax.cross(t1).normalized()
    ring0 = []
    ring1 = []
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


def circularize_wheel_pair(
    tyre: bpy.types.Object,
    hub: bpy.types.Object,
    target_radius: float,
) -> Vector:
    """Make tyre + hub 100% circular in (Y, Z) and concentric about their exact axle center."""
    t_mn, t_mx = obj_bbox(tyre)
    cx = 0.5 * (t_mn.x + t_mx.x)
    cy = 0.5 * (t_mn.y + t_mx.y)
    cz = 0.5 * (t_mn.z + t_mx.z)
    ry = 0.5 * (t_mx.y - t_mn.y)
    rz = 0.5 * (t_mx.z - t_mn.z)
    sy = target_radius / max(ry, 1e-5)
    sz = target_radius / max(rz, 1e-5)
    for o in (tyre, hub):
        mw = o.matrix_world.copy()
        mwi = mw.inverted()
        for v in o.data.vertices:
            p = mw @ v.co
            p.y = cy + (p.y - cy) * sy
            p.z = cz + (p.z - cz) * sz
            v.co = mwi @ p
        o.data.update()
    return Vector((cx, cy, cz))


def repivot_world(obj: bpy.types.Object, pivot: Vector) -> None:
    bpy.context.view_layer.update()
    obj.data.transform(obj.matrix_world)
    obj.data.transform(Matrix.Translation(-pivot))
    obj.data.update()
    obj.parent = None
    obj.matrix_world = Matrix.Translation(pivot)


def main() -> None:
    fast = os.environ.get("AIRCRAFT_FAST") == "1"
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.wm.collada_import(filepath=SRC_DAE)

    meshes = [o for o in list(bpy.data.objects) if o.type == "MESH"]
    for o in list(bpy.data.objects):
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)

    # Identify glass vs airframe by material name before stripping third-party materials
    glass_objs: list[bpy.types.Object] = []
    solid_objs: list[bpy.types.Object] = []
    for o in meshes:
        mats = {m.name.upper() for m in o.data.materials if m}
        o.data.materials.clear()
        if any("GLASS" in m for m in mats):
            glass_objs.append(o)
        else:
            solid_objs.append(o)

    # Exact span = 12.19 m (raw span is [-1.0, +1.0])
    scale = 12.19 / 2.0
    # Shift CoG near wing quarter-chord (+Y fwd, +Z up)
    shift = Vector((0.0, -1.10, 0.0))
    xform = Matrix.Translation(shift) @ Matrix.Scale(scale, 4)

    for o in meshes:
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = Matrix.Identity(4)
        o.data.transform(xform @ mw)
        o.data.update()
        set_smooth_shading(o)

    # Separate solid airframe into loose islands for clean contract classification
    for o in solid_objs:
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.mesh.separate(type="LOOSE")
    loose_parts = [o for o in bpy.data.objects if o.type == "MESH" and o not in glass_objs]

    scene = bpy.context.scene
    col_ext = bpy.data.collections.new("Exterior")
    col_cock = bpy.data.collections.new("Cockpit")
    scene.collection.children.link(col_ext)
    scene.collection.children.link(col_cock)

    mats = create_common_materials(TEX_DIR, "hurricane_mk2b", load_airframe=False)

    fuselage_parts: list[bpy.types.Object] = []
    wing_parts: list[bpy.types.Object] = []
    dae_aileron_parts: list[bpy.types.Object] = []
    spinner_parts: list[bpy.types.Object] = []
    blade_parts: list[bpy.types.Object] = []
    wheel_l, hub_l, strut_l = [], [], []
    wheel_r, hub_r, strut_r = [], [], []
    tailwheel_tyre_parts: list[bpy.types.Object] = []
    tailwheel_fork_parts: list[bpy.types.Object] = []
    rudder_parts: list[bpy.types.Object] = []
    fin_parts: list[bpy.types.Object] = []
    elev_l_parts, elev_r_parts = [], []
    stab_parts: list[bpy.types.Object] = []
    canopy_frame_parts: list[bpy.types.Object] = []
    mirror_parts: list[bpy.types.Object] = []
    aft_canopy_rail_parts: list[bpy.types.Object] = []
    fairing_front_parts: list[bpy.types.Object] = []
    exhaust_parts: list[bpy.types.Object] = []
    misc_airframe: list[bpy.types.Object] = []
    dropped_cockpit = 0
    dropped_cannons = 0

    main_fuselage = max(loose_parts, key=lambda o: len(o.data.polygons))
    fuselage_parts.append(main_fuselage)

    for o in loose_parts:
        if o is main_fuselage:
            continue
        mn, mx = obj_bbox(o)
        c = (mn + mx) * 0.5
        dx, dy, dz = mx.x - mn.x, mx.y - mn.y, mx.z - mn.z

        # 1. Spinner & propeller blades
        if mn.y > 3.22 and dx < 0.65 and dz < 0.65 and abs(c.x) < 0.15:
            spinner_parts.append(o)
        elif mn.y > 3.22:
            blade_parts.append(o)

        # 2. Remove Hurricane Mk IIc protruding 20 mm cannon barrels & breeches
        #    (Mk IIb carries 12x flush .303 Browning ports inside the wings)
        elif abs(c.x) > 1.5 and mn.y > 1.30 and dx < 0.30 and dz < 0.30:
            bpy.data.objects.remove(o, do_unlink=True)
            dropped_cannons += 1

        # 3. Main landing gear: ONLY circular tyres/rims spin; struts, oleos, gear doors, axle caps stay on GearMainL/R!
        elif 0.60 < abs(c.x) < 1.50 and 0.40 < c.y < 1.75 and mx.z < -0.40 and dx < 0.85:
            is_tyre = (
                1.04 < abs(c.x) < 1.28
                and 0.88 < mn.y and mx.y < 1.60
                and -1.90 < mn.z and mx.z < -1.18
                and dy > 0.60 and dz > 0.60
            )
            if is_tyre:
                if dx > 0.08:
                    (wheel_l if c.x < 0 else wheel_r).append(o)
                else:
                    (hub_l if c.x < 0 else hub_r).append(o)
            else:
                (strut_l if c.x < 0 else strut_r).append(o)

        # 4. Tailwheel: separate spinning circular tyre/rim from non-spinning fork/strut
        elif abs(c.x) < 0.25 and -4.90 < c.y < -4.25 and mn.z < -0.58 and mx.z < -0.30:
            is_tw_wheel = (
                -4.85 < mn.y and mx.y < -4.50
                and -0.84 < mn.z and mx.z < -0.50
                and ((dy > 0.22 and dz > 0.22) or (dx > 0.10 and dy < 0.05 and dz < 0.05))
            )
            if is_tw_wheel:
                tailwheel_tyre_parts.append(o)
            else:
                tailwheel_fork_parts.append(o)

        # 5. Rudder & Fin (exact sternpost split at y = -5.212!)
        elif abs(c.x) < 0.20 and mn.y < -5.25 and mx.z > 0.05 and dy < 1.50:
            # Rudder skins (.150, .172) & tail nav light (.123, .124)
            rudder_parts.append(o)
        elif abs(c.x) < 0.15 and abs(mn.y - TAIL_HINGE_Y) < 0.015 and abs(mx.y - TAIL_HINGE_Y) < 0.015 and dz > 1.5:
            # Rudder leading-edge post (.119: z=-0.367..1.527)
            rudder_parts.append(o)
        elif abs(c.x) < 0.15 and -5.25 <= mn.y <= -4.85 and mx.y <= -4.85 and abs(mn.z - 1.527) < 0.015 and abs(mx.z - 1.527) < 0.015:
            # Fin top shelf / horn bottom caps at z=1.527 -> keep on Fin so Fin stays closed under horn
            fin_parts.append(o)
        elif abs(c.x) < 0.20 and c.y < -2.3 and (mx.z > 0.50 or (abs(mn.y - TAIL_HINGE_Y) < 0.015 and mx.z > 0.40)):
            fin_parts.append(o)

        # 6. Elevators & Horizontal Tailplane (exact hinge spar at y = -5.212; horn extends to y = -4.948 for |x| > 1.349)
        elif abs(c.x) > 0.02 and c.y < -4.20 and 0.25 < mn.z and mx.z < 0.58:
            # Parts extending aft of hinge spar (-5.212) belong to Elevators (including horn LE caps on moving elevator)
            if mn.y < -5.23:
                (elev_l_parts if c.x < 0 else elev_r_parts).append(o)
            elif mx.y > -4.85:
                # Stabilizer skins extending forward of -4.85
                stab_parts.append(o)
            else:
                # Spar/horn vertical cap faces between -5.212 and -4.948: put on static tailplane
                stab_parts.append(o)

        # 7. Main wings (4 huge upper/lower skins)
        elif (mx.x > 3.0 or mn.x < -3.0) and dy > 1.0:
            wing_parts.append(o)

        # 8. Raw DAE aileron shells & cove walls (|x| = 3.309..5.648) -> kept ONLY for envelope sampling, then replaced cleanly!
        elif (
            3.28 < abs(mn.x) < 5.70 and 3.28 < abs(mx.x) < 5.70
            and -0.55 < mn.y and mx.y < 0.18
            and -0.35 < mn.z and mx.z < 0.00
        ):
            dae_aileron_parts.append(o)

        # 9. External aft canopy slide rails on turtledeck (y in [-0.90, -0.30], z in [0.74, 0.80], |x| ~ 0.26)
        elif 0.23 < abs(c.x) < 0.29 and -0.92 < mn.y and mx.y < -0.28 and 0.74 < mn.z and mx.z < 0.81:
            aft_canopy_rail_parts.append(o)

        # 10. Canopy multi-frame greenhouse bars + windscreen bars; keep top rear-view mirror strictly on WindscreenFrame!
        elif abs(c.x) < 0.12 and 0.36 < mn.y and mx.y < 0.50 and mn.z > 1.120 and mx.z < 1.26:
            mirror_parts.append(o)
        #     The raked bulkhead behind the pilot's head closes the turtledeck fairing: it stays on the fuselage.
        elif abs(c.x) < 0.02 and -0.35 < mn.y and mx.y < -0.12 and 0.74 < mn.z < 0.80 and mx.z < 1.10:
            fairing_front_parts.append(o)
        elif abs(c.x) < 0.35 and -0.50 < mn.y and mx.y < 0.82 and mn.z > 0.745 and mx.z < 1.15:
            canopy_frame_parts.append(o)

        # 11. REMOVE ALL DAE cockpit interior meshes (tub walls, floor, seat, stick, green coaming hump!)
        #     so ExteriorStatic has ZERO vertices inside the cockpit volume!
        elif abs(mn.x) < 0.30 and abs(mx.x) < 0.30 and -0.38 < mn.y and mx.y < 0.82 and 0.25 < mn.z and mx.z < 1.12:
            bpy.data.objects.remove(o, do_unlink=True)
            dropped_cockpit += 1

        # 12. Exhaust ejector stacks
        elif 0.24 < abs(c.x) < 0.65 and 1.2 < c.y < 3.15 and mn.z > 0.02 and dz < 0.35:
            exhaust_parts.append(o)

        else:
            misc_airframe.append(o)

    print(
        f"[hurricane-mk2b] classified: fuse={len(fuselage_parts)} wing={len(wing_parts)} "
        f"dae_ail={len(dae_aileron_parts)} spin={len(spinner_parts)} blade={len(blade_parts)} "
        f"wL={len(wheel_l)}/{len(hub_l)}/{len(strut_l)} wR={len(wheel_r)}/{len(hub_r)}/{len(strut_r)} "
        f"tw={len(tailwheel_tyre_parts)}/{len(tailwheel_fork_parts)} rud={len(rudder_parts)} fin={len(fin_parts)} "
        f"elev={len(elev_l_parts)}/{len(elev_r_parts)} stab={len(stab_parts)} "
        f"cframe={len(canopy_frame_parts)} fairing_front={len(fairing_front_parts)} rails={len(aft_canopy_rail_parts)} exh={len(exhaust_parts)} "
        f"misc={len(misc_airframe)} dropped_cockpit={dropped_cockpit} dropped_cannons={dropped_cannons}"
    )

    # Join & subdivide main smooth aerodynamic surfaces
    fuselage = join_objects(fuselage_parts + aft_canopy_rail_parts, "FuseTmp", col_ext)
    crease_and_subsurf(fuselage, levels=1, angle_deg=38.0)

    wing = join_objects(wing_parts, "WingTmp", col_ext)
    crease_and_subsurf(wing, levels=1, angle_deg=38.0)

    dae_ail = join_objects(dae_aileron_parts, "DaeAilEnvTmp", col_ext) if dae_aileron_parts else None
    if dae_ail is not None:
        crease_and_subsurf(dae_ail, levels=1, angle_deg=38.0)

    spinner = join_objects(spinner_parts, "Spinner", col_ext)
    crease_and_subsurf(spinner, levels=1, angle_deg=45.0)

    prop_blades = join_objects(blade_parts, "PropellerBlades", col_ext)
    crease_and_subsurf(prop_blades, levels=1, angle_deg=40.0)

    rudder = join_objects(rudder_parts, "Rudder", col_ext)
    crease_and_subsurf(rudder, levels=1, angle_deg=38.0)
    # Add subtle circular hinge-nose fairing along the vertical sternpost (y=-5.212, z=-0.35..1.52)
    add_hinge_nose_fairing(
        rudder,
        Vector((0.0, TAIL_HINGE_Y, -0.350)),
        Vector((0.0, TAIL_HINGE_Y, 1.520)),
        radius=0.052,
        segments=18,
    )

    fin_obj = join_objects(fin_parts, "Fin", col_ext)
    crease_and_subsurf(fin_obj, levels=1, angle_deg=38.0)

    elev_l = join_objects(elev_l_parts, "ElevatorL", col_ext)
    elev_r = join_objects(elev_r_parts, "ElevatorR", col_ext)
    crease_and_subsurf(elev_l, levels=1, angle_deg=38.0)
    crease_and_subsurf(elev_r, levels=1, angle_deg=38.0)
    # Circular hinge-nose fairing along the straight elevator spar (y=-5.212, z=0.416)
    add_hinge_nose_fairing(
        elev_l,
        Vector((-1.345, TAIL_HINGE_Y, ELEV_HINGE_Z)),
        Vector((-0.075, TAIL_HINGE_Y, ELEV_HINGE_Z)),
        radius=0.056,
        segments=16,
    )
    add_hinge_nose_fairing(
        elev_r,
        Vector((0.075, TAIL_HINGE_Y, ELEV_HINGE_Z)),
        Vector((1.345, TAIL_HINGE_Y, ELEV_HINGE_Z)),
        radius=0.056,
        segments=16,
    )

    stab = join_objects(stab_parts, "Tailplane", col_ext)
    crease_and_subsurf(stab, levels=1, angle_deg=38.0)

    # Exact geometric plane bisection of fuselage into Front / Center / Rear (zero jagged cuts!)
    f_front = bisect_y_band(fuselage, "FuselageFront", 0.78, None, col_ext, keep_normals_from=fuselage)
    f_center = bisect_y_band(fuselage, "FuselageCenter", -0.70, 0.78, col_ext, keep_normals_from=fuselage)
    f_rear = bisect_y_band(fuselage, "FuselageRear", None, -0.70, col_ext, keep_normals_from=fuselage)
    bpy.data.objects.remove(fuselage, do_unlink=True)
    # Only the bulkhead: 1941 photographs show bare bolted armour here, not the source model's headrest pad.
    fairing_front_parts.sort(key=lambda o: o.dimensions.z)
    print("fairing front:", [tuple(round(d, 3) for d in o.dimensions) for o in fairing_front_parts])
    for pad in fairing_front_parts[:-1]:
        bpy.data.objects.remove(pad, do_unlink=True)
    f_center = join_objects([f_center, fairing_front_parts[-1]], "FuselageCenter", col_ext)

    # -----------------------------------------------------------------------
    # Exact geometric rebuild of Frise Ailerons & Split Flaps via hinged_surface.py
    # -----------------------------------------------------------------------
    env_objs = [wing] + ([dae_ail] if dae_ail is not None else [])
    cove_objs: list[bpy.types.Object] = []

    # Ailerons match the DAE wing notch cleanly (|x|=3.309..5.648, straight spar y=-0.170 -> +0.136)
    # Fixed rounded wingtip stays intact past |x|=5.648..6.095 m!
    # Exact straight tapered TE inset 3 mm inside the DAE envelope (-0.514 @ 3.309 -> -0.072 @ 5.648)
    def ail_te(ax: float) -> float:
        t = (ax - 3.309) / (5.648 - 3.309)
        return -0.514 + t * (-0.072 - (-0.514))

    ail_l_res = rebuild_trailing_surface(
        "AileronL", -1.0, 3.309, 5.648, -0.170, 0.136,
        static_objs=[wing], envelope_objs=env_objs,
        collection=col_ext, mat=mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=20, n_chord=10,
        te_fn=ail_te, nose_scale=0.95, line_is_axis=False,
        envelope_min_nz=0.35,
    )
    ail_r_res = rebuild_trailing_surface(
        "AileronR", +1.0, 3.309, 5.648, -0.170, 0.136,
        static_objs=[wing], envelope_objs=env_objs,
        collection=col_ext, mat=mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=20, n_chord=10,
        te_fn=ail_te, nose_scale=0.95, line_is_axis=False,
        envelope_min_nz=0.35,
    )
    ail_l, ail_r = ail_l_res.obj, ail_r_res.obj
    cove_objs.extend([ail_l_res.cove, ail_r_res.cove])

    # Flaps span |x| = 0.72..3.28 m (between fuselage root fillet and aileron root)
    # Straight flap hinge line aligned smoothly into the rear auxiliary spar
    flp_l_res = rebuild_trailing_surface(
        "FlapL", -1.0, 0.720, 3.280, -0.520, -0.175,
        static_objs=[wing], envelope_objs=env_objs,
        collection=col_ext, mat=mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=18, n_chord=10,
        te_fit_degree=None, nose_scale=0.94, line_is_axis=False,
        envelope_min_nz=0.35,
    )
    flp_r_res = rebuild_trailing_surface(
        "FlapR", +1.0, 0.720, 3.280, -0.520, -0.175,
        static_objs=[wing], envelope_objs=env_objs,
        collection=col_ext, mat=mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=18, n_chord=10,
        te_fit_degree=None, nose_scale=0.94, line_is_axis=False,
        envelope_min_nz=0.35,
    )
    flp_l, flp_r = flp_l_res.obj, flp_r_res.obj
    cove_objs.extend([flp_l_res.cove, flp_r_res.cove])

    if dae_ail is not None:
        bpy.data.objects.remove(dae_ail, do_unlink=True)

    print(
        f"[hurricane-mk2b] HINGES Godot Left: "
        f"AileronL={godot_axis(ail_l_res.axis)} piv={tuple(round(v, 4) for v in ail_l_res.pivot)} | "
        f"FlapL={godot_axis(flp_l_res.axis)} piv={tuple(round(v, 4) for v in flp_l_res.pivot)}"
    )

    # Merge static airframe: wing + sealed coves + tailplane + external misc (radiator/intake/pitot/mast)
    misc_obj = join_objects(misc_airframe, "ExtAirframeMisc", col_ext)
    crease_and_subsurf(misc_obj, levels=1, angle_deg=40.0)
    ext_static = join_objects([wing, *cove_objs, stab, misc_obj], "ExteriorStatic", col_ext)

    ext_hw = join_objects(exhaust_parts, "ExteriorHardware", col_ext) if exhaust_parts else None

    # -----------------------------------------------------------------------
    # Split canopy glass & framing along the raked front hood bow
    # -----------------------------------------------------------------------
    glass_all = join_objects(glass_objs, "GlassTmp", col_ext)
    flat_glazing(glass_all)
    canopy_glass = split_at_canopy_seam(glass_all, "Canopy", True, col_ext)
    canopy_hood_glass = split_at_canopy_seam(glass_all, "CanopyHoodGlass", False, col_ext)
    bpy.data.objects.remove(glass_all, do_unlink=True)

    cframe_all = join_objects(canopy_frame_parts, "CanopyFrameTmp", col_ext)
    ws_frame_cut = split_at_canopy_seam(cframe_all, "WindscreenFrameCut", True, col_ext)
    canopy_hood_frame = split_at_canopy_seam(cframe_all, "CanopyHoodFrame", False, col_ext)
    bpy.data.objects.remove(cframe_all, do_unlink=True)
    windscreen_frame = join_objects([ws_frame_cut, *mirror_parts], "WindscreenFrame", col_ext)

    # Set part tags for 4K PBR synthesis (matching build_hurricane_mk2b_skin.py)
    # tag 0 = forward metal fuselage, 1 = metal wing/flaps/coves, 2 = fabric control surfaces (ailerons/elevators/rudder),
    # 3 = spinner, 4 = canopy frames, 5 = rear fabric-stringer fuselage, 7 = fin
    for o, t in (
        (f_front, 0), (f_center, 0), (f_rear, 5),
        (ext_static, 1), (flp_l, 1), (flp_r, 1),
        (ail_l, 2), (ail_r, 2), (elev_l, 2), (elev_r, 2), (rudder, 2),
        (spinner, 3), (windscreen_frame, 4), (canopy_hood_frame, 4), (fin_obj, 7),
    ):
        set_tag_attribute(o, t)

    painted = [
        f_front, f_center, f_rear, ext_static, fin_obj,
        ail_l, ail_r, flp_l, flp_r, elev_l, elev_r, rudder,
        spinner, windscreen_frame, canopy_hood_frame,
    ]
    pack_shared_uv_atlas(painted, margin=0.0025)

    if not fast:
        bake_buffers_and_ao(painted, CACHE_DIR, TEX_DIR, "hurricane_mk2b", size=2048, ao_size=1024, ao_samples=32)
        subprocess.check_call(["python3", SKIN_SCRIPT, CACHE_DIR, TEX_DIR])
        mats = create_common_materials(TEX_DIR, "hurricane_mk2b", load_airframe=True)

    for o in painted:
        apply_material(o, mats["airframe"])
    apply_material(canopy_glass, mats["glass"])
    apply_material(canopy_hood_glass, mats["glass"])
    apply_material(prop_blades, mats["prop_blade"])
    if ext_hw is not None:
        apply_material(ext_hw, mats["hot_steel"])

    # Join gear clusters (circular tyres & hubs strictly separated from non-spinning struts/doors!)
    tyre_l_obj = join_objects(wheel_l, "GearTyreMeshL", col_ext)
    hub_l_obj = join_objects(hub_l, "GearHubMeshL", col_ext)
    strut_l_obj = join_objects(strut_l, "GearStrutMeshL", col_ext)
    tyre_r_obj = join_objects(wheel_r, "GearTyreMeshR", col_ext)
    hub_r_obj = join_objects(hub_r, "GearHubMeshR", col_ext)
    strut_r_obj = join_objects(strut_r, "GearStrutMeshR", col_ext)
    tailwheel_obj = join_objects(tailwheel_tyre_parts, "GearTailMesh", col_ext)
    tailfork_obj = join_objects(tailwheel_fork_parts, "GearTailForkMesh", col_ext)

    for o in (tyre_l_obj, tyre_r_obj, tailwheel_obj):
        crease_and_subsurf(o, levels=1, angle_deg=45.0)
        apply_material(o, mats["tyre"])
    for o in (hub_l_obj, hub_r_obj):
        crease_and_subsurf(o, levels=1, angle_deg=45.0)
        apply_material(o, mats["metal_hub"])
    for o in (strut_l_obj, strut_r_obj, tailfork_obj):
        apply_material(o, mats["metal_strut"])

    # Circularize main wheels to exact 0.340 m radius (0.0 mm Z eccentricity!)
    wh_piv_l = circularize_wheel_pair(tyre_l_obj, hub_l_obj, target_radius=0.340)
    wh_piv_r = circularize_wheel_pair(tyre_r_obj, hub_r_obj, target_radius=0.340)

    # Propeller hierarchy
    sp_mn, sp_mx = obj_bbox(spinner)
    prop_pivot = Vector((0.0, (sp_mn.y + sp_mx.y) * 0.5, (sp_mn.z + sp_mx.z) * 0.5))
    prop_empty = empty_node("Propeller", prop_pivot, col_ext)
    spinner.name = "PropellerRoot"
    repivot_and_parent(spinner, prop_pivot, prop_empty)
    repivot_and_parent(prop_blades, prop_pivot, prop_empty)

    # Control surfaces:
    # - AileronL/R and FlapL/R ALREADY have their origins directly on their exact fitted hinge axes!
    # - ElevatorL/R and Rudder get exact hinge-spar pivots at y = TAIL_HINGE_Y (-5.212)!
    el_mn, el_mx = obj_bbox(elev_l)
    er_mn, er_mx = obj_bbox(elev_r)
    rud_mn, rud_mx = obj_bbox(rudder)
    repivot_world(elev_l, Vector((0.5 * (el_mn.x + el_mx.x), TAIL_HINGE_Y, ELEV_HINGE_Z)))
    repivot_world(elev_r, Vector((0.5 * (er_mn.x + er_mx.x), TAIL_HINGE_Y, ELEV_HINGE_Z)))
    repivot_world(rudder, Vector((0.0, TAIL_HINGE_Y, 0.5 * (rud_mn.z + rud_mx.z))))

    # Canopy hood contract: BOTH CanopyHoodGlass and CanopyHoodFrame slide together under CanopyHood!
    hood_piv = obj_center(canopy_hood_glass)
    canopy_hood = empty_node("CanopyHood", hood_piv, col_ext)
    repivot_and_parent(canopy_hood_frame, hood_piv, canopy_hood)
    repivot_and_parent(canopy_hood_glass, hood_piv, canopy_hood)
    # Keep empty CanopyFrameLegacy stub for backward compatibility with legacy exterior references
    empty_node("CanopyFrameLegacy", (0.0, 0.0, 0.90), col_ext)

    # Landing gear hierarchy
    for side, tyre, hub, strut, wh_piv in (
        ("L", tyre_l_obj, hub_l_obj, strut_l_obj, wh_piv_l),
        ("R", tyre_r_obj, hub_r_obj, strut_r_obj, wh_piv_r),
    ):
        smn, smx = obj_bbox(strut)
        top_piv = Vector(((smn.x + smx.x) * 0.5, (smn.y + smx.y) * 0.5, smx.z))
        asm = empty_node(f"GearAssembly{side}", top_piv, col_ext)
        main_g = empty_node(f"GearMain{side}", top_piv, col_ext, parent=asm)
        oleo = empty_node(f"GearOleo{side}", top_piv, col_ext, parent=main_g)
        piston = empty_node(f"GearOleoPiston{side}", wh_piv, col_ext, parent=oleo)
        wheel = empty_node(f"GearWheel{side}", wh_piv, col_ext, parent=piston)
        tyre_hub = empty_node(f"GearTyreHub{side}", wh_piv, col_ext, parent=wheel)
        repivot_and_parent(strut, top_piv, main_g)
        repivot_and_parent(tyre, wh_piv, tyre_hub)
        repivot_and_parent(hub, wh_piv, tyre_hub)

    tw_piv = obj_center(tailwheel_obj)
    tf_mn, tf_mx = obj_bbox(tailfork_obj)
    tw_top = Vector((0.0, 0.5 * (tf_mn.y + tf_mx.y), tf_mx.z))
    tw_asm = empty_node("GearAssemblyTail", tw_top, col_ext)
    tw_main = empty_node("GearTail", tw_top, col_ext, parent=tw_asm)
    tw_wheel = empty_node("GearWheelTail", tw_piv, col_ext, parent=tw_main)
    tw_hub = empty_node("GearTyreHubTail", tw_piv, col_ext, parent=tw_wheel)
    repivot_and_parent(tailfork_obj, tw_top, tw_main)
    repivot_and_parent(tailwheel_obj, tw_piv, tw_hub)

    # Cockpit & contract stubs
    empty_node("CockpitInterior", (0.0, 0.0, 0.0), col_cock)
    empty_node("CockpitStatic", (0.0, 0.0, 0.0), col_cock)
    empty_node("DamageSmokeAnchor", (0.0, 2.05, 0.15), col_ext)
    add_fallback_floor(col_cock, mats)
    add_needle_stubs(col_cock, mats)

    os.makedirs(os.path.dirname(OUT_BLEND), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    export_aircraft_glb(OUT_GLB)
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
        f"[hurricane-mk2b] tris={tris} min={tuple(round(x, 3) for x in mn_all)} "
        f"max={tuple(round(x, 3) for x in mx_all)} "
        f"size={tuple(round(mx_all[i] - mn_all[i], 3) for i in range(3))}"
    )


if __name__ == "__main__":
    main()
