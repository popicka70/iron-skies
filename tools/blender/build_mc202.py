"""Build the photoreal Macchi C.202 Folgore (`mc202`) exterior from vetted CC0 1.0 mgg8 GLB.

Adapts the unpacked CC0 1.0 Public Domain donor (`mgg8` "airmuseums", Sketchfab
`3c078c6a7488484b99ed8406a35764db`, SHA-256 `2ed1330ae1f60737`, unpacked locally via
`@gltf-transform/cli` outside Git) into the Iron Skies Blender datum (+Y nose,
+X starboard, +Z up, CoG at origin, thrust axis Z = 0.000 m, exact 10.580 m asymmetric
span [-5.390 m port / +5.190 m starboard] x 8.850 m length):

- Unconditionally strips 100% of bundled source materials, embedded WebP/PNG textures,
  source UVs, ALL floating 3D fascist fasces wing roundels, port cowl emblem shield,
  fuselage unit badges/codes, fin Savoy cross + royal coat of arms, nose stencil text,
  and donor low-poly cockpit interior junk via strict mechanical-island whitelisting.
- Levels from ground stance (`Rz(180 deg)` then `Rx(-14.5064 deg)`), shifts CoG to
  origin with thrust axis `Z = 0.000 m`, preserving exact 8.850 m published length.
- Synthesizes Mario Castoldi's historical `+0.20 m` port wing extension (`-5.390 m` port
  vs `+5.190 m` starboard, `10.580 m` total span) smoothly outboard of `|X| = 3.250 m`
  while preserving wing dihedral slope, keeping inner wing/flaps/main gear/7.7 mm wing
  guns 100% symmetric, and shifting the port pitot & wingtip nav light cleanly.
- Rescales the 3-blade Piaggio P.1001 propeller (`Propeller` -> `Spinner` +
  `PropellerBlades`) radially to exact published 3.050 m diameter (`R = 1.525 m`).
- Slices watertight `FuselageFront`/`FuselageCenter`/`FuselageRear` cleanly enclosing
  the cockpit opening, builds plane-bisected zero-pivot `AileronL/R`, `FlapL/R`,
  `ElevatorL/R`, and continuous `Fin` + vertical-sternpost `Rudder` (`Pivot = Vec3F.Zero`).
- Retains authentic DB 601/RA.1000 cowling, chin oil cooler + grille, ventral radiator
  bath + grilles, port tropical sand-filter supercharger intake + louvres, 12 inline
  exhaust stubs + baffles, 2x synchronized nose 12.7 mm Breda-SAFAT gun ports, 2x wing
  7.7 mm Breda-SAFAT gun barrels, port pitot, dorsal aerial mast/wire, and nav lights.
- Stage 1 placeholder undercarriage (`GearMainL/R`, `GearTail`) is replaced cleanly by
  Stage 2 `art/aircraft/mc202/gear.toml` + `tools/blender/build_gear.py` (ADR-0065).
- Packs unified 4K `UVMap`, bakes world pos/nrm/tag + Cycles AO, synthesizes 100%
  original Protected ADR-0015 Regia Aeronautica *Nocciola Chiaro 4* + *anelli di fumo*
  ("smoke rings") 4K PBR skin, runs `skin_closure.close_skin()`, saves
  `art/aircraft/mc202/mc202.blend`, and exports `game/assets/aircraft/mc202/model/mc202_lod0.glb`.

Copyright (c) Iron Skies contributors. All rights reserved (Protected — ADR-0015).
"""

from __future__ import annotations

import argparse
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
    tube_from_points,
)
from hinged_surface import (  # noqa: E402
    chord_fraction_hinge,
    godot_axis,
    rebuild_trailing_surface,
)
from skin_closure import close_skin  # noqa: E402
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
    make_material,
    pack_shared_uv_atlas,
    repivot_and_parent,
    set_smooth_shading,
    set_tag_attribute,
)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
XDG_CACHE = os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache"))
DEFAULT_SRC_GLB = os.path.join(
    XDG_CACHE, "iron-skies", "sketchfab-ww2-airwar-20270102", "unpacked", "mc202_unpacked.glb"
)
OUT_GLB = os.path.join(ROOT, "game/assets/aircraft/mc202/model/mc202_lod0.glb")
OUT_BLEND = os.path.join(ROOT, "art/aircraft/mc202/mc202.blend")
TEX_DIR = os.path.join(ROOT, "game/assets/aircraft/mc202/model/textures")
CACHE_DIR = os.path.join(XDG_CACHE, "iron-skies", "mc202", "skin_bake")
SKIN_SCRIPT = os.path.join(ROOT, "tools/blender/build_mc202_skin.py")

# Exact donor leveling & CoG alignment (thrust axis Z = 0.000 m, length = 8.850 m)
LEVEL_PITCH_DEG = 14.5064
Y_COG_SHIFT = 1.2800
Z_COG_SHIFT = 1.2242

# Authentic Castoldi +20 cm port wing extension outboard of |X| = 3.250 m splice rib
DONOR_HALF_SPAN = 5.2865
ASYM_SPLIT_X = 3.2500
PORT_TARGET_X = 5.3900
STBD_TARGET_X = 5.1900
WING_DIHEDRAL_DZ_DX = 0.0460  # Measured donor outer-wing dihedral slope (2.63 deg)

# Published Piaggio P.1001 3-blade propeller diameter = 3.050 m (R = 1.525 m)
PROP_TARGET_RADIUS_M = 1.525

# Canopy, fuselage cockpit cut, and rudder sternpost stations (final Blender coords)
CANOPY_WS_BOW_Y = -0.515      # Windscreen rear bow / side-hinged hood front bow
CANOPY_HOOD_AFT_Y = -1.095    # Side-hinged hood aft bow / fixed rear canopy front
FUSE_CUT_FWD_Y = -0.120       # Ahead of windscreen foot (-0.180)
FUSE_CUT_AFT_Y = -1.340       # Behind fixed rear canopy (-1.275)
RUDDER_HINGE_Y = -4.475       # Vertical rudder sternpost (leveled donor y = -3.195)

# Authoritative hero pilot eye datum (Blender frame: +X right, +Y nose, +Z up)
PILOT_EYE_BLENDER = (0.000, -0.840, 0.855)


def map_asymmetric_wing_point(p: Vector) -> Vector:
    """Apply Mario Castoldi's +0.20 m port wing extension smoothly outboard of |X| = 3.250 m.

    Port outer wing (-3.250..-5.2865) stretches smoothly to -5.3900 m; starboard outer
    wing (+3.250..+5.2865) scales smoothly to +5.1900 m (total span 10.580 m, +20.0 cm
    port delta). Adjusts Z along the measured outer-wing dihedral so there is zero kink.
    """
    ax = abs(p.x)
    if ax <= ASYM_SPLIT_X:
        return p.copy()
    raw_out = DONOR_HALF_SPAN - ASYM_SPLIT_X
    if p.x < 0.0:
        new_ax = ASYM_SPLIT_X + (ax - ASYM_SPLIT_X) * ((PORT_TARGET_X - ASYM_SPLIT_X) / raw_out)
        new_x = -new_ax
    else:
        new_ax = ASYM_SPLIT_X + (ax - ASYM_SPLIT_X) * ((STBD_TARGET_X - ASYM_SPLIT_X) / raw_out)
        new_x = new_ax
    dz = (new_ax - ax) * WING_DIHEDRAL_DZ_DX
    return Vector((new_x, p.y, p.z + dz))


def apply_wing_asymmetry(obj: bpy.types.Object | None) -> None:
    if obj is None or obj.type != "MESH":
        return
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    changed = False
    for v in bm.verts:
        if abs(v.co.x) > ASYM_SPLIT_X:
            v.co = map_asymmetric_wing_point(v.co)
            changed = True
    if changed:
        bm.normal_update()
        bm.to_mesh(obj.data)
        obj.data.update()
    bm.free()


def obj_bbox(o: bpy.types.Object | None) -> tuple[Vector, Vector]:
    if o is None or o.type != "MESH" or len(o.data.vertices) == 0:
        return Vector((0, 0, 0)), Vector((0, 0, 0))
    pts = [o.matrix_world @ v.co for v in o.data.vertices]
    return (
        Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
        Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))),
    )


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


def separate_welded_islands(
    src: bpy.types.Object,
    col: bpy.types.Collection,
    weld_dist: float = 0.001,
    prefix: str = "Isl",
) -> list[bpy.types.Object]:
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


def weld_and_orient(o: bpy.types.Object, dist: float = 0.0012, check_volume: bool = True) -> None:
    if o is None or o.type != "MESH" or len(o.data.polygons) == 0:
        return
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=dist)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    if check_volume:
        visited = set()
        for f0 in bm.faces:
            if f0.index in visited:
                continue
            comp = []
            stack = [f0]
            visited.add(f0.index)
            while stack:
                f = stack.pop()
                comp.append(f)
                for e in f.edges:
                    for nf in e.link_faces:
                        if nf.index not in visited:
                            visited.add(nf.index)
                            stack.append(nf)
            if len(comp) >= 12 and all(len(e.link_faces) == 2 for f in comp for e in f.edges):
                vol = 0.0
                for f in comp:
                    v0 = f.verts[0].co
                    for k in range(1, len(f.verts) - 1):
                        vol += v0.dot(f.verts[k].co.cross(f.verts[k + 1].co))
                if vol < -1e-6:
                    bmesh.ops.reverse_faces(bm, faces=comp)
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()
    set_smooth_shading(o)


def orient_airframe_outward(obj: bpy.types.Object) -> None:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    bm.normal_update()
    visited: set[int] = set()
    for f0 in bm.faces:
        if f0.index in visited:
            continue
        comp = []
        st = [f0]
        visited.add(f0.index)
        while st:
            f = st.pop()
            comp.append(f)
            for e in f.edges:
                for nf in e.link_faces:
                    if nf.index not in visited:
                        visited.add(nf.index)
                        st.append(nf)
        ys = [f.calc_center_median().y for f in comp]
        zs = [f.calc_center_median().z for f in comp]
        cy = 0.5 * (min(ys) + max(ys))
        cz = 0.5 * (min(zs) + max(zs))
        score = 0.0
        for f in comp:
            c = f.calc_center_median()
            if abs(c.x) > 0.65:
                ref = Vector((c.x, cy, cz))
            elif c.y < -3.3 and c.z > 0.40:
                ref = Vector((0.0, c.y, c.z))
            else:
                ref = Vector((0.0, c.y, 0.02))
            score += (c - ref).dot(f.normal) * f.calc_area()
        if score < 0.0:
            bmesh.ops.reverse_faces(bm, faces=comp)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    set_smooth_shading(obj)


def bisect_plane_split(
    src: bpy.types.Object,
    plane_co: Vector,
    plane_no: Vector,
    name_pos: str,
    name_neg: str,
    col: bpy.types.Collection,
    keep_normals_from: bpy.types.Object | None = None,
) -> tuple[bpy.types.Object, bpy.types.Object]:
    pos_obj = duplicate_mesh(src, name_pos, col)
    neg_obj = duplicate_mesh(src, name_neg, col)
    for obj, clear_inner, clear_outer in ((pos_obj, True, False), (neg_obj, False, True)):
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
        bmesh.ops.bisect_plane(
            bm, geom=geom, dist=1e-4,
            plane_co=plane_co, plane_no=plane_no,
            clear_inner=clear_inner, clear_outer=clear_outer,
            use_snap_center=False,
        )
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        degen = [f for f in bm.faces if f.calc_area() < 1e-7]
        if degen:
            bmesh.ops.delete(bm, geom=degen, context="FACES")
            bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()
        set_smooth_shading(obj)
        if keep_normals_from is not None and len(obj.data.polygons) > 0:
            mod = obj.modifiers.new("SmoothSeam", "DATA_TRANSFER")
            mod.object = keep_normals_from
            mod.use_loop_data = True
            mod.data_types_loops = {"CUSTOM_NORMAL"}
            mod.loop_mapping = "POLYINTERP_NEAREST"
            bpy.ops.object.select_all(action="DESELECT")
            obj.select_set(True)
            bpy.context.view_layer.objects.active = obj
            bpy.ops.object.modifier_apply(modifier=mod.name)
    return pos_obj, neg_obj


def deduplicate_double_walled_glass(obj: bpy.types.Object) -> None:
    """Keep single outward-facing canopy glass sheet so cockpit BVH inside() has odd ray parity."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.001)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    to_delete = []
    for f in bm.faces:
        c = f.calc_center_median()
        rad = Vector((c.x, 0.0, max(0.02, c.z - 0.62)))
        if rad.length > 1e-4:
            rad.normalize()
            if f.normal.dot(rad) < 0.08:
                to_delete.append(f)
    if to_delete:
        bmesh.ops.delete(bm, geom=to_delete, context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    set_smooth_shading(obj)


def build_canopy_frames(
    glass_obj: bpy.types.Object,
    y_stations: list[float],
    name: str,
    col: bpy.types.Collection,
    add_rails: bool = True,
) -> bpy.types.Object:
    bm_g = bmesh.new()
    bm_g.from_mesh(glass_obj.data)
    bm_g.verts.ensure_lookup_table()
    bvh = BVHTree.FromBMesh(bm_g)
    bm_g.free()

    parts = []
    for idx, yy in enumerate(y_stations):
        pts = []
        for k in range(17):
            ang = math.radians(-85.0 + 170.0 * k / 16.0)
            orig = Vector((0.0, yy, 0.63))
            d = Vector((math.sin(ang), 0.0, math.cos(ang))).normalized()
            hit, _, _, _ = bvh.ray_cast(orig + d * 0.70, -d, 0.85)
            if hit is not None:
                pts.append(hit + d * 0.004)
        if len(pts) >= 5:
            parts.append(tube_from_points(f"{name}_arch_{idx}", pts, 0.011, col, resolution=2))

    if add_rails and len(y_stations) >= 2:
        y0, y1 = min(y_stations), max(y_stations)
        for ang_deg in (-78.0, -32.0, 32.0, 78.0):
            ang = math.radians(ang_deg)
            d = Vector((math.sin(ang), 0.0, math.cos(ang))).normalized()
            pts = []
            for k in range(12):
                yy = y0 + (y1 - y0) * k / 11.0
                orig = Vector((0.0, yy, 0.63))
                hit, _, _, _ = bvh.ray_cast(orig + d * 0.70, -d, 0.85)
                if hit is not None:
                    pts.append(hit + d * 0.0035)
            if len(pts) >= 4:
                r = 0.012 if abs(ang_deg) > 70 else 0.009
                parts.append(tube_from_points(f"{name}_rail_{int(ang_deg)}", pts, r, col, resolution=2))

    return join_objects(parts, name, col)


def build_stage1_placeholder_gear(mats: dict[str, bpy.types.Material], col: bpy.types.Collection):
    """Build Stage 1 placeholder undercarriage (replaced by Stage 2 art/aircraft/mc202/gear.toml)."""
    out = {}
    tyre_r = 0.325
    wh_z_bot = -1.660
    wh_z_ctr = wh_z_bot + tyre_r  # -1.335 m
    wh_y_ctr = 0.620
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        wh_x_ctr = sgn * 1.450
        top_x = sgn * 1.480
        top_z = -0.340
        strut = join_objects(
            [
                cylinder_between(
                    f"GearUpperOleo{side}",
                    Vector((top_x, 0.490, top_z)),
                    Vector((wh_x_ctr + sgn * 0.03, wh_y_ctr, -0.98)),
                    0.048, col, vertices=12,
                ),
                cylinder_between(
                    f"GearLowerPiston{side}",
                    Vector((wh_x_ctr + sgn * 0.03, wh_y_ctr, -0.96)),
                    Vector((wh_x_ctr + sgn * 0.04, wh_y_ctr, wh_z_ctr)),
                    0.034, col, vertices=12,
                ),
                cylinder_between(
                    f"GearAxle{side}",
                    Vector((wh_x_ctr + sgn * 0.06, wh_y_ctr, wh_z_ctr)),
                    Vector((wh_x_ctr - sgn * 0.06, wh_y_ctr, wh_z_ctr)),
                    0.026, col, vertices=10,
                ),
            ],
            f"GearStrut{side}",
            col,
        )
        tyre = cylinder(f"GearWheel{side}_tyre", (wh_x_ctr, wh_y_ctr, wh_z_ctr), tyre_r, 0.195, col, axis=(1, 0, 0), vertices=24)
        hub = cylinder(f"GearWheel{side}_hub", (wh_x_ctr, wh_y_ctr, wh_z_ctr), 0.155, 0.205, col, axis=(1, 0, 0), vertices=18)
        door = box(f"GearDoor{side}", (wh_x_ctr + sgn * 0.09, wh_y_ctr, -0.88), (0.018, 0.26, 0.90), col)
        set_smooth_shading(tyre)
        set_smooth_shading(hub)
        out[side] = (strut, tyre, hub, door, Vector((wh_x_ctr, wh_y_ctr, wh_z_ctr)))

    tw_ctr = Vector((0.0, -4.695, -0.186))
    tw_fork = cylinder_between("GearTail_fork", Vector((0.0, -4.64, 0.06)), tw_ctr, 0.020, col, vertices=10)
    tw_tyre = cylinder("GearWheelTail_tyre", tw_ctr, 0.145, 0.105, col, axis=(1, 0, 0), vertices=20)
    tw_hub = cylinder("GearWheelTail_hub", tw_ctr, 0.072, 0.112, col, axis=(1, 0, 0), vertices=16)
    set_smooth_shading(tw_tyre)
    set_smooth_shading(tw_hub)
    return out, (tw_fork, tw_tyre, tw_hub, tw_ctr)


def build_exterior_cockpit_legacy(mats: dict[str, bpy.types.Material], col: bpy.types.Collection) -> bpy.types.Object:
    """Exterior-only simplified cockpit tub (hidden in hero cockpit view; pilot ships in mc202_pilot.glb)."""
    tub = box("LegacyTub", (0.0, -0.78, 0.34), (0.50, 0.96, 0.46), col, mats["cockpit_dark"])
    ensure_box_uvs(tub)
    return join_objects([tub], "CanopyFrameLegacy", col)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--src", default=DEFAULT_SRC_GLB)
    parser.add_argument("--fast", action="store_true")
    parser.add_argument("--reuse-bake", action="store_true", help="Reuse cached 4K bake buffers & textures if present")
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    fast = args.fast or os.environ.get("AIRCRAFT_FAST", "0") == "1"
    reuse_bake = args.reuse_bake

    src_glb = os.path.abspath(os.path.expanduser(args.src))
    if not os.path.exists(src_glb):
        raise FileNotFoundError(f"Missing unpacked MC.202 donor GLB: {src_glb}")

    bpy.ops.wm.read_factory_settings(use_empty=True)
    col_ext = bpy.data.collections.new("Exterior")
    col_cock = bpy.data.collections.new("Cockpit")
    col_tmp = bpy.data.collections.new("Tmp")
    for c in (col_ext, col_cock, col_tmp):
        bpy.context.scene.collection.children.link(c)

    bpy.ops.import_scene.gltf(filepath=src_glb)

    # Clean-room strip: unconditionally purge 100% of donor materials and images immediately
    for img in list(bpy.data.images):
        bpy.data.images.remove(img, do_unlink=True)
    for mat in list(bpy.data.materials):
        bpy.data.materials.remove(mat, do_unlink=True)

    # Align to Iron Skies Blender flight datum (+Y nose, +X stbd, +Z up, CoG at origin, thrust Z = 0)
    M_level = Matrix.Rotation(math.radians(-LEVEL_PITCH_DEG), 4, "X") @ Matrix.Rotation(math.radians(180.0), 4, "Z")
    M_final = Matrix.Translation((0.0, -Y_COG_SHIFT, -Z_COG_SHIFT)) @ M_level

    named: dict[str, bpy.types.Object] = {}
    for o in list(bpy.context.scene.objects):
        if o.type == "MESH":
            o.data.materials.clear()
            while o.data.uv_layers:
                o.data.uv_layers.remove(o.data.uv_layers[0])
            o.data.transform(M_final @ o.matrix_world)
            o.parent = None
            o.matrix_world = Matrix.Identity(4)
            o.data.update()
            for c in list(o.users_collection):
                c.objects.unlink(o)
            col_tmp.objects.link(o)
            named[o.name] = o
        else:
            bpy.data.objects.remove(o, do_unlink=True)

    # -----------------------------------------------------------------------
    # 1. Classify painted airframe islands (`canopy_frame_hood_end`)
    # -----------------------------------------------------------------------
    air_islands = separate_welded_islands(named["canopy_frame_hood_end"], col_tmp, weld_dist=0.001, prefix="Air")
    fuse_parts: list[bpy.types.Object] = []
    wing_parts: list[bpy.types.Object] = []
    hstab_parts: list[bpy.types.Object] = []
    fin_parts: list[bpy.types.Object] = []
    radiator_parts: list[bpy.types.Object] = []

    for isl in air_islands:
        mn, mx = obj_bbox(isl)
        ctr = (mn + mx) * 0.5
        sz = mx - mn
        nf = len(isl.data.polygons)
        # Drop donor gear doors (replaced by Stage 2 gear.toml)
        if 1.05 < abs(ctr.x) < 1.50 and ctr.z < -0.25:
            bpy.data.objects.remove(isl, do_unlink=True)
            continue
        # Drop donor canopy frame bars (rebuilt cleanly conforming to single-walled glazing)
        if abs(ctr.x) < 0.36 and -1.30 < ctr.y < -0.15 and ctr.z > 0.62:
            bpy.data.objects.remove(isl, do_unlink=True)
            continue
        # Drop tiny rudder hinge knuckles (rebuilt clean cove)
        if abs(ctr.x) < 0.05 and -4.55 < ctr.y < -4.42 and ctr.z > 0.80:
            bpy.data.objects.remove(isl, do_unlink=True)
            continue
        # Vertical fin & rudder (y < -3.2, z > 0.35, |x| < 0.12)
        if abs(ctr.x) < 0.12 and ctr.y < -3.20 and ctr.z > 0.35 and sz.z > 0.80:
            fin_parts.append(isl)
            continue
        # Horizontal tailplane + elevators + tips (y < -3.3, z in [0.15, 0.40])
        if ctr.y < -3.30 and 0.15 < ctr.z < 0.42 and sz.x < 1.8 and nf < 6000:
            hstab_parts.append(isl)
            continue
        # Twin ventral radiator housings (|x| in [0.25, 0.75], y in [-1.5, -0.2], z < -0.15)
        if 0.25 < abs(ctr.x) < 0.75 and -1.55 < ctr.y < -0.20 and ctr.z < -0.15:
            radiator_parts.append(isl)
            continue
        # Main fuselage + nose cowl ring + chin oil cooler fairing
        if abs(ctr.x) < 0.12 and (sz.y > 4.0 or ctr.y > 1.45):
            fuse_parts.append(isl)
            continue
        # Main wing center box + inner/outer wings + flaps + ailerons + wingtips + splice ribs
        if -1.00 < ctr.y < 1.50:
            wing_parts.append(isl)
            continue
        # Anything unexpected gets logged and dropped
        print(f"[mc202] drop unclassified airframe island f={nf} ctr={ctr} sz={sz}")
        bpy.data.objects.remove(isl, do_unlink=True)

    # -----------------------------------------------------------------------
    # 2. Strict mechanical whitelist on `aerial_mast` (ZERO fasces/decals/junk!)
    # -----------------------------------------------------------------------
    hw_islands = separate_welded_islands(named["aerial_mast"], col_tmp, weld_dist=0.001, prefix="Hw")
    prop_blades: list[bpy.types.Object] = []
    supercharger_painted: list[bpy.types.Object] = []
    hw_dark: list[bpy.types.Object] = []
    hw_metal: list[bpy.types.Object] = []
    hw_exhaust: list[bpy.types.Object] = []
    hw_gun: list[bpy.types.Object] = []
    nav_tail_objs: list[bpy.types.Object] = []
    dropped_hw = 0

    for isl in hw_islands:
        mn, mx = obj_bbox(isl)
        ctr = (mn + mx) * 0.5
        sz = mx - mn
        nf = len(isl.data.polygons)

        # (A) 3 Propeller blades (y ~ +3.06, large 4700+ face islands)
        if nf > 3000 and ctr.y > 2.85 and ctr.y < 3.25:
            prop_blades.append(isl)
            continue

        # (B) Port tropical sand-filter supercharger duct (x = -0.64..-0.37, y = +0.90..+2.50, z ~ +0.095)
        if -0.66 < ctr.x < -0.35 and 0.85 < ctr.y < 2.52 and -0.06 < ctr.z < 0.25 and nf >= 100:
            if sz.y > 0.50:
                # Main aerodynamic duct tube -> painted camouflaged airframe!
                supercharger_painted.append(isl)
            else:
                # Front intake ring + 13 tropical sand-filter louvres -> dark metal hardware
                hw_dark.append(isl)
            continue

        # (C) Nose cowl backplate behind spinner (x ~ 0, y ~ +2.785, sz ~ 0.60)
        if abs(ctr.x) < 0.05 and 2.65 < ctr.y < 2.95 and abs(ctr.z) < 0.05 and sz.x > 0.45:
            hw_dark.append(isl)
            continue

        # (D) 12 inline RA.1000 / DB 601Aa exhaust stubs (6 port + 6 stbd) + 2 baffle plates
        if 0.38 < abs(ctr.x) < 0.54 and 1.35 < ctr.y < 2.45 and -0.25 < ctr.z < -0.05:
            if nf == 48 or (nf == 108 and sz.y > 0.80):
                hw_exhaust.append(isl)
                continue

        # (E) 2x synchronized nose 12.7 mm Breda-SAFAT gun ports (|x| ~ 0.155, y ~ +2.835, z ~ +0.387)
        if 0.10 < abs(ctr.x) < 0.22 and 2.75 < ctr.y < 2.95 and 0.32 < ctr.z < 0.45:
            hw_gun.append(isl)
            continue

        # (F) 2x wing 7.7 mm Breda-SAFAT gun ports (|x| ~ 1.740, y ~ +1.168, z ~ -0.306)
        if 1.68 < abs(ctr.x) < 1.80 and 1.10 < ctr.y < 1.25 and -0.36 < ctr.z < -0.25:
            hw_gun.append(isl)
            continue

        # (G) Port wing pitot tube (x ~ -4.620, y ~ +1.346, z ~ -0.167) -> shifted with port wing!
        if ctr.x < -4.50 and 0.95 < ctr.y < 1.75 and -0.25 < ctr.z < -0.08:
            apply_wing_asymmetry(isl)
            hw_metal.append(isl)
            continue

        # (H) Dorsal radio aerial mast (y ~ -1.206, z ~ +1.265) & wire (sz.y > 2.5)
        if abs(ctr.x) < 0.03 and ctr.z > 0.90 and (sz.y > 2.5 or (sz.z > 0.45 and -1.30 < ctr.y < -1.10)):
            hw_dark.append(isl)
            continue

        # (I) Tailcone navigation light (x ~ 0, y ~ -5.315, z ~ +0.286)
        if abs(ctr.x) < 0.04 and ctr.y < -5.20 and 0.22 < ctr.z < 0.35:
            nav_tail_objs.append(isl)
            continue

        # (J) Ventral radiator front grilles (|x| ~ 0.52, y ~ -0.335, z ~ -0.60)
        if 0.32 < abs(ctr.x) < 0.72 and -0.45 < ctr.y < -0.25 and -0.75 < ctr.z < -0.45:
            hw_dark.append(isl)
            continue

        # (K) Port wing-root boarding footstep (x ~ -0.337, y ~ -1.395, z ~ -0.30)
        if -0.40 < ctr.x < -0.28 and -1.50 < ctr.y < -1.30 and -0.38 < ctr.z < -0.22:
            hw_dark.append(isl)
            continue

        # EVERYTHING ELSE IS UNCONDITIONALLY STRIPPED (fascist fasces roundels, cowl shield,
        # fuselage emblems/codes, fin Savoy cross + royal arms, nose stencils, donor gear, cockpit junk!)
        dropped_hw += 1
        bpy.data.objects.remove(isl, do_unlink=True)

    print(
        f"[mc202] whitelist kept: blades={len(prop_blades)} sc_tube={len(supercharger_painted)} "
        f"exhaust={len(hw_exhaust)} guns={len(hw_gun)} dark={len(hw_dark)} metal={len(hw_metal)} "
        f"tail_nav={len(nav_tail_objs)}; STRIPPED={dropped_hw} decal/fasces/gear/junk islands"
    )
    assert len(prop_blades) == 3, f"Expected 3 propeller blades, found {len(prop_blades)}"
    assert len(hw_exhaust) == 14, f"Expected 12 exhaust stubs + 2 baffles, found {len(hw_exhaust)}"
    assert len(hw_gun) == 4, f"Expected 2 nose + 2 wing gun muzzles, found {len(hw_gun)}"

    # Keep chin oil cooler & belly radiator grilles from `oil_cooler`
    hw_dark.append(named["oil_cooler"])

    # -----------------------------------------------------------------------
    # 3. Build clean fuselage, carve cockpit opening & slice 3-way
    # -----------------------------------------------------------------------
    fuse_all = join_objects(fuse_parts + supercharger_painted, "FuseAll", col_tmp)
    weld_and_orient(fuse_all, dist=0.0012, check_volume=False)
    decimate(fuse_all, 0.34)
    weld_and_orient(fuse_all, dist=0.0012, check_volume=False)
    orient_airframe_outward(fuse_all)

    # Carve clean open cockpit sill strictly inside canopy footprint so cockpit view is unobstructed
    bm = bmesh.new()
    bm.from_mesh(fuse_all.data)
    bm.faces.ensure_lookup_table()
    cock_del = []
    for f in bm.faces:
        c = f.calc_center_median()
        if -1.26 < c.y < -0.20 and abs(c.x) < 0.275 and c.z > 0.625 and f.normal.z > 0.20:
            cock_del.append(f)
    if cock_del:
        bmesh.ops.delete(bm, geom=cock_del, context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        bm.to_mesh(fuse_all.data)
        fuse_all.data.update()
    bm.free()

    fuse_ref = duplicate_mesh(fuse_all, "FuseNormalRef", col_tmp)
    fuse_front, fuse_mid_rear = bisect_plane_split(
        fuse_all, Vector((0.0, FUSE_CUT_FWD_Y, 0.0)), Vector((0.0, 1.0, 0.0)),
        "FuselageFront", "FuseMidRear", col_tmp, keep_normals_from=fuse_ref,
    )
    fuse_center, fuse_rear = bisect_plane_split(
        fuse_mid_rear, Vector((0.0, FUSE_CUT_AFT_Y, 0.0)), Vector((0.0, 1.0, 0.0)),
        "FuselageCenter", "FuselageRear", col_tmp, keep_normals_from=fuse_ref,
    )
    for o in (fuse_front, fuse_center, fuse_rear):
        col_tmp.objects.unlink(o)
        col_ext.objects.link(o)

    # Ventral radiator housings (merged into ExteriorStatic with part_tag = 6)
    rad_obj = join_objects(radiator_parts, "RadiatorBathTmp", col_tmp)
    weld_and_orient(rad_obj, dist=0.0012, check_volume=False)
    orient_airframe_outward(rad_obj)

    # -----------------------------------------------------------------------
    # 4. Fin & Rudder (continuous tip outline + vertical sternpost hinge)
    # -----------------------------------------------------------------------
    fin_all = join_objects(fin_parts, "FinAll", col_tmp)
    weld_and_orient(fin_all, dist=0.0015, check_volume=False)
    decimate(fin_all, 0.35)
    weld_and_orient(fin_all, dist=0.0015, check_volume=False)
    orient_airframe_outward(fin_all)
    fin_ref = duplicate_mesh(fin_all, "FinNormalRef", col_tmp)

    fin_obj, rudder_obj = bisect_plane_split(
        fin_all, Vector((0.0, RUDDER_HINGE_Y, 0.90)), Vector((0.0, 1.0, 0.0)),
        "Fin", "Rudder", col_ext, keep_normals_from=fin_ref,
    )
    rudder_piv = Vector((0.0, RUDDER_HINGE_Y, 0.90))
    rudder_axis = Vector((0.0, 0.0, 1.0))
    rudder_obj.data.transform(Matrix.Translation(-rudder_piv))
    rudder_obj.data.update()
    rudder_obj.location = rudder_piv

    # -----------------------------------------------------------------------
    # 5. Wings (Castoldi +20 cm port extension!) & HStab + zero-pivot surfaces
    # -----------------------------------------------------------------------
    wing_raw = join_objects(wing_parts, "WingRaw", col_tmp)
    apply_wing_asymmetry(wing_raw)
    weld_and_orient(wing_raw, dist=0.0015, check_volume=False)
    decimate(wing_raw, 0.30)
    weld_and_orient(wing_raw, dist=0.0015, check_volume=False)
    orient_airframe_outward(wing_raw)

    hstab_raw = join_objects(hstab_parts, "HStabRaw", col_tmp)
    weld_and_orient(hstab_raw, dist=0.0015, check_volume=False)
    decimate(hstab_raw, 0.30)
    weld_and_orient(hstab_raw, dist=0.0015, check_volume=False)
    orient_airframe_outward(hstab_raw)

    mats = create_common_materials(TEX_DIR, "mc202", load_airframe=False)
    mats["wheel_well"] = make_material("wheel_well_grigio", (0.34, 0.38, 0.36), metallic=0.18, roughness=0.58)
    mats["cockpit_dark"] = make_material("cockpit_grigio_azzurro", (0.28, 0.33, 0.32), metallic=0.10, roughness=0.68)

    wing_r, wing_l = bisect_plane_split(wing_raw, Vector((0, 0, 0)), Vector((1, 0, 0)), "WingR", "WingL", col_tmp)
    hstab_r, hstab_l = bisect_plane_split(hstab_raw, Vector((0, 0, 0)), Vector((1, 0, 0)), "HStabR", "HStabL", col_tmp)
    wing_l_env = duplicate_mesh(wing_l, "WingL_Env", col_tmp)
    wing_r_env = duplicate_mesh(wing_r, "WingR_Env", col_tmp)
    hstab_l_env = duplicate_mesh(hstab_l, "HStabL_Env", col_tmp)
    hstab_r_env = duplicate_mesh(hstab_r, "HStabR_Env", col_tmp)

    # Flaps stay 100% symmetric inboard of |X| = 3.25 m splice rib (0.95..3.22 m)
    flp_l_yr, flp_l_yt = chord_fraction_hinge([wing_l_env], side=-1, x_root=0.96, x_tip=3.20, fraction=0.72, y_probe=0.30)
    flp_r_yr, flp_r_yt = chord_fraction_hinge([wing_r_env], side=+1, x_root=0.96, x_tip=3.20, fraction=0.72, y_probe=0.30)
    # Ailerons follow Castoldi outer panels: port 3.32..5.08 m, stbd 3.32..4.91 m
    ail_l_yr, ail_l_yt = chord_fraction_hinge([wing_l_env], side=-1, x_root=3.32, x_tip=5.06, fraction=0.74, y_probe=0.35)
    ail_r_yr, ail_r_yt = chord_fraction_hinge([wing_r_env], side=+1, x_root=3.32, x_tip=4.90, fraction=0.74, y_probe=0.35)
    # Elevators span 0.18..1.44 m
    el_l_yr, el_l_yt = chord_fraction_hinge([hstab_l_env], side=-1, x_root=0.18, x_tip=1.42, fraction=0.62, y_probe=-4.10)
    el_r_yr, el_r_yt = chord_fraction_hinge([hstab_r_env], side=+1, x_root=0.18, x_tip=1.42, fraction=0.62, y_probe=-4.10)

    surf_ail_l = rebuild_trailing_surface(
        "AileronL", -1, 3.32, 5.06, ail_l_yr, ail_l_yt,
        [wing_l], [wing_l_env], col_ext, mats["airframe"],
    )
    surf_ail_r = rebuild_trailing_surface(
        "AileronR", +1, 3.32, 4.90, ail_r_yr, ail_r_yt,
        [wing_r], [wing_r_env], col_ext, mats["airframe"],
    )
    surf_flp_l = rebuild_trailing_surface(
        "FlapL", -1, 0.96, 3.20, flp_l_yr, flp_l_yt,
        [wing_l], [wing_l_env], col_ext, mats["airframe"],
    )
    surf_flp_r = rebuild_trailing_surface(
        "FlapR", +1, 0.96, 3.20, flp_r_yr, flp_r_yt,
        [wing_r], [wing_r_env], col_ext, mats["airframe"],
    )
    surf_el_l = rebuild_trailing_surface(
        "ElevatorL", -1, 0.18, 1.42, el_l_yr, el_l_yt,
        [hstab_l], [hstab_l_env], col_ext, mats["airframe"],
    )
    surf_el_r = rebuild_trailing_surface(
        "ElevatorR", +1, 0.18, 1.42, el_r_yr, el_r_yt,
        [hstab_r], [hstab_r_env], col_ext, mats["airframe"],
    )

    wing_static = join_objects(
        [wing_l, wing_r, surf_ail_l.cove, surf_ail_r.cove, surf_flp_l.cove, surf_flp_r.cove],
        "WingStatic",
        col_tmp,
    )
    hstab_static = join_objects(
        [hstab_l, hstab_r, surf_el_l.cove, surf_el_r.cove],
        "HStabStatic",
        col_tmp,
    )
    set_tag_attribute(wing_static, 1)
    set_tag_attribute(hstab_static, 5)
    set_tag_attribute(rad_obj, 6)
    ext_static = join_objects([wing_static, hstab_static, rad_obj], "ExteriorStatic", col_ext)
    set_smooth_shading(ext_static)

    # -----------------------------------------------------------------------
    # 6. Canopy glazing (strip raw sight glass #001, single-walled outward) & frames
    # -----------------------------------------------------------------------
    glass_islands = separate_welded_islands(named["canopy_glass"], col_tmp, weld_dist=0.001, prefix="Glass")
    glass_islands.sort(key=lambda o: -len(o.data.polygons))
    glass_main = glass_islands[0]
    for extra_g in glass_islands[1:]:
        bpy.data.objects.remove(extra_g, do_unlink=True)
    decimate(glass_main, 0.38)
    deduplicate_double_walled_glass(glass_main)

    ws_glass, hood_and_rear = bisect_plane_split(
        glass_main, Vector((0.0, CANOPY_WS_BOW_Y, 0.80)), Vector((0.0, 1.0, 0.0)),
        "Canopy", "HoodAndRear", col_tmp,
    )
    hood_glass, rear_glass = bisect_plane_split(
        hood_and_rear, Vector((0.0, CANOPY_HOOD_AFT_Y, 0.80)), Vector((0.0, 1.0, 0.0)),
        "CanopyHoodGlass", "RearCanopyGlass", col_tmp,
    )
    for g in (ws_glass, hood_glass, rear_glass):
        col_tmp.objects.unlink(g)
        col_ext.objects.link(g)
        apply_material(g, mats["glass"])
        ensure_box_uvs(g)

    ws_frame = build_canopy_frames(ws_glass, [-0.195, -0.512], "WindscreenFrame", col_ext, add_rails=True)
    hood_frame = build_canopy_frames(hood_glass, [-0.520, -0.795, -1.090], "CanopyHoodFrame", col_ext, add_rails=True)
    rear_frame = build_canopy_frames(rear_glass, [-1.100, -1.255], "RearCanopyFrame", col_ext, add_rails=True)

    canopy_hood = empty_node("CanopyHood", (0.0, -0.800, 0.650), col_ext)
    repivot_and_parent(hood_glass, Vector((0.0, -0.800, 0.650)), canopy_hood)
    repivot_and_parent(hood_frame, Vector((0.0, -0.800, 0.650)), canopy_hood)

    # -----------------------------------------------------------------------
    # 7. Propeller (rescaled radially to exact 3.050 m diameter) & Spinner
    # -----------------------------------------------------------------------
    spinner_obj = named["spinner"]
    col_tmp.objects.unlink(spinner_obj)
    col_ext.objects.link(spinner_obj)
    decimate(spinner_obj, 0.30)
    weld_and_orient(spinner_obj, dist=0.001, check_volume=False)
    spinner_obj.name = "Spinner"
    spinner_obj.data.name = "Spinner"

    blades_obj = join_objects(prop_blades, "PropellerBlades", col_ext)
    decimate(blades_obj, 0.16)
    weld_and_orient(blades_obj, dist=0.001, check_volume=False)
    # Rescale blades radially around (0, y, 0) to exact R = 1.525 m (3.050 m diameter)
    b_pts = [v.co for v in blades_obj.data.vertices]
    cur_r = max(math.hypot(p.x, p.z) for p in b_pts)
    r_scale = PROP_TARGET_RADIUS_M / max(cur_r, 0.1)
    bm_b = bmesh.new()
    bm_b.from_mesh(blades_obj.data)
    for v in bm_b.verts:
        v.co.x *= r_scale
        v.co.z *= r_scale
    bm_b.normal_update()
    bm_b.to_mesh(blades_obj.data)
    bm_b.free()
    blades_obj.data.update()
    apply_material(blades_obj, mats["prop_blade"])
    ensure_box_uvs(blades_obj)

    prop_hub_y = 0.5 * (min(p.y for p in b_pts) + max(p.y for p in b_pts))
    prop_pivot = Vector((0.0, prop_hub_y, 0.0))
    prop_empty = empty_node("Propeller", prop_pivot, col_ext)
    repivot_and_parent(spinner_obj, prop_pivot, prop_empty)
    repivot_and_parent(blades_obj, prop_pivot, prop_empty)

    # -----------------------------------------------------------------------
    # 8. Exterior Hardware (12 exhausts, sand-filter grille, guns, pitot, aerial, nav lights)
    # -----------------------------------------------------------------------
    nav_red = named["nav_red"]
    nav_green = named["nav_green"]
    apply_wing_asymmetry(nav_red)
    apply_wing_asymmetry(nav_green)
    apply_material(nav_red, mats["port_lens"])
    apply_material(nav_green, mats["starboard_lens"])

    for o in hw_dark:
        apply_material(o, mats["dark"])
    for o in hw_metal:
        apply_material(o, mats["metal_strut"])
    for o in hw_exhaust:
        apply_material(o, mats["hot_steel"])
    for o in hw_gun:
        apply_material(o, mats["gun_metal"])
    for o in nav_tail_objs:
        apply_material(o, mats["tail_lens"])

    hw_all = hw_dark + hw_metal + hw_exhaust + hw_gun + nav_tail_objs + [nav_red, nav_green]
    for o in hw_all:
        ensure_box_uvs(o)
    ext_hw = join_objects(hw_all, "ExteriorHardware", col_ext)
    set_smooth_shading(ext_hw)

    # -----------------------------------------------------------------------
    # 9. Stage 1 Placeholder Landing Gear & Mandatory Contract Stubs
    # -----------------------------------------------------------------------
    main_gear, tail_gear = build_stage1_placeholder_gear(mats, col_ext)
    gear_doors_painted: list[bpy.types.Object] = []
    for side in ("L", "R"):
        strut, tyre, hub, door, wh_ctr = main_gear[side]
        sgn = -1.0 if side == "L" else 1.0
        piv = Vector((sgn * 1.480, 0.490, -0.340))
        gm = empty_node(f"GearMain{side}", piv, col_ext)
        apply_material(strut, mats["metal_strut"])
        apply_material(tyre, mats["tyre"])
        apply_material(hub, mats["metal_hub"])
        ensure_box_uvs(strut)
        ensure_box_uvs(tyre)
        ensure_box_uvs(hub)
        repivot_and_parent(strut, piv, gm)
        repivot_and_parent(door, piv, gm)
        repivot_and_parent(tyre, wh_ctr, gm)
        repivot_and_parent(hub, wh_ctr, gm)
        gear_doors_painted.append(door)

    tw_fork, tw_tyre, tw_hub, tw_ctr = tail_gear
    tw_piv = Vector((0.0, -4.640, 0.060))
    gt = empty_node("GearTail", tw_piv, col_ext)
    apply_material(tw_fork, mats["metal_strut"])
    apply_material(tw_tyre, mats["tyre"])
    apply_material(tw_hub, mats["metal_hub"])
    ensure_box_uvs(tw_fork)
    ensure_box_uvs(tw_tyre)
    ensure_box_uvs(tw_hub)
    repivot_and_parent(tw_fork, tw_piv, gt)
    repivot_and_parent(tw_tyre, tw_ctr, gt)
    repivot_and_parent(tw_hub, tw_ctr, gt)

    # Exterior-only cockpit tub stub & mandatory CockpitInterior + DamageSmokeAnchor
    build_exterior_cockpit_legacy(mats, col_ext)
    cock_root = empty_node("CockpitInterior", (0.0, -0.78, 0.40), col_cock)
    empty_node("CockpitStatic", (0.0, -0.78, 0.40), col_cock, parent=cock_root)
    fl = add_fallback_floor(col_cock, mats, center=(0.0, -0.78, 0.14), size=(0.48, 0.90, 0.04))
    repivot_and_parent(fl, Vector((0.0, -0.78, 0.14)), cock_root)
    add_needle_stubs(col_cock, mats, origin=(0.0, -0.35, 0.56))
    for o in list(col_cock.objects):
        if o.name.startswith("Needle"):
            repivot_and_parent(o, o.location.copy(), cock_root)

    empty_node("DamageSmokeAnchor", (0.0, 1.85, 0.10), col_ext)

    # -----------------------------------------------------------------------
    # 10. Purge temporary staging meshes BEFORE UV pack & Cycles bake!
    # -----------------------------------------------------------------------
    for o in list(col_tmp.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(col_tmp)

    # Assign `part_tag` vertex attribute cleanly on every painted airframe object
    # (ext_static already has part_tag 1 on wings and 5 on hstab!)
    tagged_groups = [
        (0, [fuse_front, fuse_center, fuse_rear]),
        (2, [surf_ail_l.obj, surf_ail_r.obj, surf_el_l.obj, surf_el_r.obj, rudder_obj]),
        (3, [spinner_obj]),
        (4, [ws_frame, hood_frame, rear_frame]),
        (6, gear_doors_painted),
        (7, [fin_obj]),
        (8, [surf_flp_l.obj, surf_flp_r.obj]),
    ]
    painted: list[bpy.types.Object] = [ext_static]
    for tag_val, group in tagged_groups:
        for o in group:
            if o is not None and o.type == "MESH" and len(o.data.polygons) > 0:
                set_tag_attribute(o, tag_val)
                painted.append(o)

    if not fast:
        pack_shared_uv_atlas(painted, margin=0.0025)
        tex_albedo = os.path.join(TEX_DIR, "mc202_paint_albedo.png")
        if reuse_bake and os.path.exists(tex_albedo) and os.path.exists(os.path.join(CACHE_DIR, "pos.npy")):
            print(f"[mc202] --reuse-bake: reusing existing 4K bake & textures in {TEX_DIR}")
        else:
            bake_buffers_and_ao(painted, CACHE_DIR, TEX_DIR, "mc202", size=4096, ao_size=1024, ao_samples=32)
            subprocess.run(["python3", SKIN_SCRIPT, CACHE_DIR, TEX_DIR], check=True)
        airframe_mat = create_common_materials(TEX_DIR, "mc202", load_airframe=True)["airframe"]
        for o in painted:
            apply_material(o, airframe_mat)
    else:
        for o in painted:
            ensure_box_uvs(o)
            apply_material(o, mats["airframe"])

    # Triangulate any n-gons and ensure clean UVs before skin closure & export
    bpy.context.view_layer.update()
    for o in bpy.data.objects:
        if o.type == "MESH":
            bm_t = bmesh.new()
            bm_t.from_mesh(o.data)
            ngons = [f for f in bm_t.faces if len(f.verts) > 4]
            if ngons:
                bmesh.ops.triangulate(bm_t, faces=ngons)
                bm_t.to_mesh(o.data)
                o.data.update()
            bm_t.free()
            o.data.validate(verbose=False)
            if not o.data.uv_layers:
                ensure_box_uvs(o)

    # Close any inside-out or open skin shells prior to saving Stage 1 .blend & LOD0
    if not fast:
        close_skin()

    # Print exact measured telemetry & zero-pivot Godot hinge axes
    all_pts = [o.matrix_world @ v.co for o in bpy.context.scene.objects if o.type == "MESH" for v in o.data.vertices]
    x0, x1 = min(p.x for p in all_pts), max(p.x for p in all_pts)
    y0, y1 = min(p.y for p in all_pts), max(p.y for p in all_pts)
    z0, z1 = min(p.z for p in all_pts), max(p.z for p in all_pts)
    total_tris = sum(len(o.data.loop_triangles) for o in bpy.context.scene.objects if o.type == "MESH" and (o.data.calc_loop_triangles() or True))
    print(f"[mc202] BBOX: X=[{x0:+.4f}, {x1:+.4f}] (span={x1-x0:.4f}m, port-stbd={abs(x0)-x1:+.4f}m)")
    print(f"[mc202] BBOX: Y=[{y0:+.4f}, {y1:+.4f}] (length={y1-y0:.4f}m), Z=[{z0:+.4f}, {z1:+.4f}] (H={z1-z0:.4f}m)")
    print(f"[mc202] TOTAL TRIS (Stage 1): {total_tris:,}")
    print(f"[mc202] HINGE AileronL godot_axis = {godot_axis(surf_ail_l.axis)}")
    print(f"[mc202] HINGE AileronR godot_axis = {godot_axis(surf_ail_r.axis)}")
    print(f"[mc202] HINGE FlapL    godot_axis = {godot_axis(surf_flp_l.axis)}")
    print(f"[mc202] HINGE FlapR    godot_axis = {godot_axis(surf_flp_r.axis)}")
    print(f"[mc202] HINGE ElevatorL godot_axis = {godot_axis(surf_el_l.axis)}")
    print(f"[mc202] HINGE Rudder   godot_axis = {godot_axis(rudder_axis)}")

    os.makedirs(os.path.dirname(OUT_BLEND), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    print(f"[mc202] saved {OUT_BLEND}")
    export_aircraft_glb(OUT_GLB)


if __name__ == "__main__":
    main()
