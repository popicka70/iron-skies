"""Build the photoreal Mitsubishi A6M2 Model 21 Zero (`a6m2`) exterior from vetted CC BY 4.0 GLB.

Adapts `~/.cache/iron-skies/a6m2_donor/mitsubishi_a6m2_zero_-_zeke.glb`
(Savinien B. / `SavinienBerault`, Sketchfab `d701787b75fa4c979792b0c0c14221e2`,
CC BY 4.0, SHA-256 `050cad164c8cee4f`, SolidWorks 2018 original CAD) into the
Iron Skies Blender datum (+Y nose, +X starboard, +Z up, CoG at origin, thrust
axis Z = 0.000 m, exact 12.000 m span x 9.060 m length):
- Strips 100% of bundled materials, 11 embedded PNG textures, UVs, raw SolidWorks
  cockpit interior junk, and the static centerline drop tank (replaced by Iron
  Skies' interactive jettisonable `tank-330l-ijn` store in `loadouts.json`).
- Levels +12.34 deg from ground stance to flight datum, rotates to +Y nose /
  +X starboard, scales to exact published 12.000 m span x 9.060 m length, and
  seats physical CoG at origin.
- Scales the 3-blade Sumitomo-Hamilton propeller (`Propeller` -> `Spinner` +
  `PropellerBlades`) to exact published 2.900 m diameter (R = 1.450 m).
- Slices watertight `FuselageFront`/`FuselageCenter`/`FuselageRear`, `Fin`, and
  exact plane-bisected zero-pivot `AileronL/R`, `FlapL/R`, `ElevatorL/R`, and
  vertical sternpost `Rudder` with sealed coves (`Pivot = Vec3F.Zero`).
- Splits the multi-framed greenhouse canopy cleanly into `Canopy` (`WindscreenFrame`),
  sliding `CanopyHood` (`CanopyHoodGlass` + `CanopyHoodFrame`), fixed rear glazing
  (`RearCanopyGlass` + `RearCanopyFrame`), and exterior-only `CanopyFrameLegacy`
  (seated IJN pilot).
- Builds Nakajima Sakae 12 twin-row radial detail, 2x synchronized 7.7 mm Type 97
  cowling blast troughs, 2x protruding wing-mounted 20 mm Type 99 Model 1 cannon
  barrels, lower-cowl collector exhausts, port wingtip pitot, dorsal aerial mast,
  carrier arresting tailhook, Aotake wheel-well recesses, and Stage 1 placeholder
  undercarriage (`GearMainL/R`, `GearOleoL/R`, `GearWheelL/R`, `GearDoorL/R`,
  `GearTail`, `GearWheelTail`). The shipped undercarriage, wheel wells, leg doors,
  and independently belly-hinged `GearInnerDoorL/R` / `GearTailDoorL/R` are owned
  by Stage 2 `art/aircraft/a6m2/gear.toml` + `tools/blender/build_gear.py` (Spec 0136).
- Packs unified 4K `UVMap`, bakes world pos/nrm/tag + Cycles AO, synthesizes 100%
  original Protected ADR-0015 December 1941 IJN Akagi `AI-101` J3 Ameiro PBR skin,
  and exports `game/assets/aircraft/a6m2/model/a6m2_lod0.glb` + `art/aircraft/a6m2/a6m2.blend`.

Copyright (c) Iron Skies contributors. All rights reserved (Protected — ADR-0015).
"""

from __future__ import annotations

import argparse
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
from aircraft_common import (  # noqa: E402
    box,
    cylinder,
    cylinder_between,
    mesh_object,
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
DEFAULT_SRC_GLB = os.path.expanduser("~/.cache/iron-skies/a6m2_donor/mitsubishi_a6m2_zero_-_zeke.glb")
FALLBACK_SRC_GLB = os.path.expanduser("~/Downloads/mitsubishi_a6m2_zero_-_zeke.glb")
OUT_GLB = os.path.join(ROOT, "game/assets/aircraft/a6m2/model/a6m2_lod0.glb")
OUT_BLEND = os.path.join(ROOT, "art/aircraft/a6m2/a6m2.blend")
TEX_DIR = os.path.join(ROOT, "game/assets/aircraft/a6m2/model/textures")
CACHE_DIR = os.path.expanduser("~/.cache/iron-skies/a6m2/skin_bake")
SKIN_SCRIPT = os.path.join(ROOT, "tools/blender/build_a6m2_skin.py")

# Published A6M2 Model 21 geometry
TARGET_SPAN = 12.000
TARGET_LENGTH = 9.060
LEVEL_PITCH_DEG = 12.34
RAW_CENTER_Y = 6.13
Y_COG_SHIFT = 2.650
PROP_RADIUS_M = 1.450  # 2.90 m 3-blade Sumitomo-Hamilton constant-speed propeller

# Canopy & fuselage cockpit cut stations (Blender +Y forward, CoG at origin)
CANOPY_WS_BOW_Y = 0.200
CANOPY_HOOD_AFT_Y = -0.600
FUSE_CUT_FWD_Y = 0.735
FUSE_CUT_AFT_Y = -1.825
RUDDER_HINGE_Y = -5.420

# Authoritative hero pilot eye datum (Blender frame)
PILOT_EYE_BLENDER = (0.000, -0.320, 0.790)


def obj_bbox(o: bpy.types.Object | None) -> tuple[Vector, Vector]:
    if o is None or o.type != "MESH" or len(o.data.vertices) == 0:
        return Vector((0, 0, 0)), Vector((0, 0, 0))
    pts = [o.matrix_world @ v.co for v in o.data.vertices]
    return (
        Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
        Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))),
    )


def obj_center(o: bpy.types.Object | None) -> Vector:
    mn, mx = obj_bbox(o)
    return (mn + mx) * 0.5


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


def split_by_face_pred(src: bpy.types.Object, name_keep: str, name_drop: str,
                       pred, col: bpy.types.Collection) -> tuple[bpy.types.Object, bpy.types.Object]:
    """Partition faces of src into two objects without losing any triangles."""
    mw = src.matrix_world
    keep_obj = duplicate_mesh(src, name_keep, col)
    drop_obj = duplicate_mesh(src, name_drop, col)
    for obj, want in ((keep_obj, True), (drop_obj, False)):
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        del_faces = [f for f in bm.faces if bool(pred(mw @ f.calc_center_median(), f)) != want]
        if del_faces:
            bmesh.ops.delete(bm, geom=del_faces, context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()
    return keep_obj, drop_obj


def bisect_plane_split(src: bpy.types.Object, plane_co: Vector, plane_no: Vector,
                       name_pos: str, name_neg: str, col: bpy.types.Collection,
                       cap_pos: bool = False, cap_neg: bool = False) -> tuple[bpy.types.Object, bpy.types.Object]:
    """Cleanly bisect a mesh along an exact mathematical plane."""
    pos_obj = duplicate_mesh(src, name_pos, col)
    neg_obj = duplicate_mesh(src, name_neg, col)
    for obj, clear_inner, clear_outer, do_cap in (
        (pos_obj, True, False, cap_pos),
        (neg_obj, False, True, cap_neg),
    ):
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
        bmesh.ops.bisect_plane(
            bm, geom=geom, dist=1e-4,
            plane_co=plane_co, plane_no=plane_no,
            clear_inner=clear_inner, clear_outer=clear_outer,
            use_snap_center=False,
        )
        if do_cap:
            boundary = [e for e in bm.edges if len(e.link_faces) == 1]
            if boundary:
                try:
                    bmesh.ops.contextual_create(bm, geom=boundary)
                except Exception:
                    pass
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()
        set_smooth_shading(obj)
    return pos_obj, neg_obj


def orient_airframe_outward(obj: bpy.types.Object) -> None:
    """Orient disconnected mesh shells outward relative to the airframe's local axis (fixes open/inverted CAD shells)."""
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
        # Estimate local axis point for each face: fuselage/fin -> (0, y, 0.05), wing/hstab -> (x, y_mid, z_mid)
        xs = [f.calc_center_median().x for f in comp]
        ys = [f.calc_center_median().y for f in comp]
        zs = [f.calc_center_median().z for f in comp]
        cx = 0.5 * (min(xs) + max(xs))
        cy = 0.5 * (min(ys) + max(ys))
        cz = 0.5 * (min(zs) + max(zs))
        score = 0.0
        for f in comp:
            c = f.calc_center_median()
            if abs(c.x) > 0.65:
                ref = Vector((c.x, cy, cz))
            elif c.y < -3.7 and c.z > 0.20:
                ref = Vector((0.0, c.y, c.z))
            else:
                ref = Vector((0.0, c.y, -0.02))
            score += (c - ref).dot(f.normal) * f.calc_area()
        if score < 0.0:
            bmesh.ops.reverse_faces(bm, faces=comp)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    set_smooth_shading(obj)


def deduplicate_double_walled_glass(obj: bpy.types.Object) -> None:
    """Strip the SolidWorks inner glazing wall so canopy glass is a clean single outer sheet (odd ray parity)."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.001)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    to_delete = []
    for f in bm.faces:
        c = f.calc_center_median()
        # Outward radial direction from the canopy longitudinal axis (0, c.y, 0.44)
        rad = Vector((c.x, 0.0, max(0.02, c.z - 0.44)))
        if rad.length > 1e-4:
            rad.normalize()
            # Keep only outer-facing sheet (delete inner wall facing inward & bottom rim thickness caps)
            if f.normal.dot(rad) < 0.10:
                to_delete.append(f)
    if to_delete:
        bmesh.ops.delete(bm, geom=to_delete, context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    set_smooth_shading(obj)


def build_canopy_frames(glass_obj: bpy.types.Object, y_stations: list[float], name: str,
                        col: bpy.types.Collection, add_rails: bool = True) -> bpy.types.Object:
    """Build crisp greenhouse framing arches & side rails conforming tightly to the outer canopy glass."""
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
            orig = Vector((0.0, yy, 0.45))
            d = Vector((math.sin(ang), 0.0, math.cos(ang))).normalized()
            hit, _, _, _ = bvh.ray_cast(orig + d * 0.90, -d, 1.0)
            if hit is not None:
                pts.append(hit + d * 0.004)
        if len(pts) >= 5:
            parts.append(tube_from_points(f"{name}_arch_{idx}", pts, 0.011, col, resolution=2))

    if add_rails and len(y_stations) >= 2:
        y0, y1 = min(y_stations), max(y_stations)
        for ang_deg in (-78.0, -34.0, 0.0, 34.0, 78.0):
            ang = math.radians(ang_deg)
            d = Vector((math.sin(ang), 0.0, math.cos(ang))).normalized()
            pts = []
            for k in range(12):
                yy = y0 + (y1 - y0) * k / 11.0
                orig = Vector((0.0, yy, 0.45))
                hit, _, _, _ = bvh.ray_cast(orig + d * 0.90, -d, 1.0)
                if hit is not None:
                    pts.append(hit + d * 0.0035)
            if len(pts) >= 4:
                r = 0.012 if abs(ang_deg) > 70 else 0.009
                parts.append(tube_from_points(f"{name}_rail_{int(ang_deg)}", pts, r, col, resolution=2))

    return join_objects(parts, name, col)


def build_sakae12_engine(mats: dict[str, bpy.types.Material], col: bpy.types.Collection) -> list[bpy.types.Object]:
    """Build procedural Nakajima NK1C Sakae 12 14-cylinder twin-row radial inside the cowl opening."""
    parts = []
    cc = cylinder("Sakae_Crankcase", (0.0, 2.04, 0.0), 0.21, 0.34, col, mats["metal_hub"], axis=(0, 1, 0), vertices=18)
    parts.append(cc)
    back = cylinder("Sakae_Baffle", (0.0, 1.66, 0.0), 0.54, 0.04, col, mats["dark"], axis=(0, 1, 0), vertices=24)
    parts.append(back)
    for row, (y_cyl, ph) in enumerate(((1.98, 0.0), (1.79, math.pi / 7.0))):
        for k in range(7):
            a = ph + k * (2.0 * math.pi / 7.0)
            p0 = Vector((0.18 * math.cos(a), y_cyl, 0.18 * math.sin(a)))
            p1 = Vector((0.49 * math.cos(a), y_cyl, 0.49 * math.sin(a)))
            cyl = cylinder_between(f"Sakae_C{row}_{k}", p0, p1, 0.068, col, mats["gun_metal"], vertices=10)
            parts.append(cyl)
            pr0 = Vector((0.17 * math.cos(a + 0.07), y_cyl + 0.045, 0.17 * math.sin(a + 0.07)))
            pr1 = Vector((0.46 * math.cos(a + 0.07), y_cyl + 0.035, 0.46 * math.sin(a + 0.07)))
            pr = cylinder_between(f"Sakae_PR{row}_{k}", pr0, pr1, 0.009, col, mats["metal_strut"], vertices=6)
            parts.append(pr)
    for sgn, lbl in ((-1.0, "L"), (1.0, "R")):
        ex = cylinder_between(
            f"Sakae_Exh_{lbl}",
            Vector((sgn * 0.36, 1.50, -0.34)),
            Vector((sgn * 0.47, 1.24, -0.38)),
            0.038, col, mats["hot_steel"], vertices=10,
        )
        parts.append(ex)
    return parts


def build_exterior_hardware(mats: dict[str, bpy.types.Material], col: bpy.types.Collection) -> bpy.types.Object:
    """Build Zero exterior hardware: Sakae 12, Type 97 cowl guns, Type 99 wing cannons, antenna, tailhook, nav lights."""
    parts = build_sakae12_engine(mats, col)

    for sgn, lbl in ((-1.0, "L"), (1.0, "R")):
        g = cylinder_between(
            f"Type97_Barrel_{lbl}",
            Vector((sgn * 0.145, 1.55, 0.44)),
            Vector((sgn * 0.145, 2.05, 0.44)),
            0.015, col, mats["gun_metal"], vertices=8,
        )
        parts.append(g)

    for sgn, lbl in ((-1.0, "L"), (1.0, "R")):
        c_shroud = cylinder_between(
            f"Type99_Shroud_{lbl}",
            Vector((sgn * 2.48, 0.72, -0.255)),
            Vector((sgn * 2.48, 1.00, -0.255)),
            0.030, col, mats["gun_metal"], vertices=10,
        )
        c_barrel = cylinder_between(
            f"Type99_Barrel_{lbl}",
            Vector((sgn * 2.48, 0.96, -0.255)),
            Vector((sgn * 2.48, 1.20, -0.255)),
            0.019, col, mats["gun_metal"], vertices=10,
        )
        parts.extend([c_shroud, c_barrel])

    pitot = cylinder_between("Pitot_Port", Vector((-4.22, 0.72, -0.10)), Vector((-4.22, 1.22, -0.10)), 0.011, col, mats["metal_strut"], vertices=8)
    parts.append(pitot)

    mast = cylinder_between("AerialMast", Vector((0.0, -1.36, 0.74)), Vector((0.0, -1.30, 1.72)), 0.014, col, mats["dark"], vertices=8)
    wire = cylinder_between("AerialWire", Vector((0.0, -1.30, 1.70)), Vector((0.0, -5.22, 1.72)), 0.004, col, mats["dark"], vertices=5)
    parts.extend([mast, wire])

    hook_arm = cylinder_between("TailhookArm", Vector((0.0, -3.55, -0.46)), Vector((0.0, -4.45, -0.48)), 0.016, col, mats["dark"], vertices=8)
    hook_tip = box("TailhookTip", (0.0, -4.47, -0.52), (0.036, 0.09, 0.06), col, mats["dark"])
    parts.extend([hook_arm, hook_tip])

    for nm, loc, mk in (
        ("NavLightPort", (-5.98, 0.05, 0.02), "port_lens"),
        ("NavLightStbd", (+5.98, 0.05, 0.02), "starboard_lens"),
        ("NavLightTail", (0.0, -6.04, 0.25), "tail_lens"),
    ):
        nl = box(nm, loc, (0.05, 0.09, 0.04), col, mats[mk])
        parts.append(nl)

    for p in parts:
        ensure_box_uvs(p)
    return join_objects(parts, "ExteriorHardware", col)


def build_exterior_cockpit_legacy(mats: dict[str, bpy.types.Material], col: bpy.types.Collection) -> bpy.types.Object:
    """Exterior-only seated IJN pilot figure + simplified tub (hidden in hero cockpit view)."""
    parts = []
    tub = box("LegacyTub", (0.0, -0.35, 0.16), (0.56, 1.15, 0.56), col, mats["cockpit_dark"])
    parts.append(tub)
    torso = cylinder("LegacyPilotTorso", (0.0, -0.46, 0.48), 0.15, 0.36, col, mats["pilot_suit"], axis=(0, 0, 1), vertices=12)
    head = cylinder("LegacyPilotHead", (0.0, -0.42, 0.74), 0.105, 0.17, col, mats["pilot_helmet"], axis=(0, 0, 1), vertices=12)
    parts.extend([torso, head])
    for p in parts:
        ensure_box_uvs(p)
    return join_objects(parts, "CanopyFrameLegacy", col)


def build_main_gear_pair(leg_d: bpy.types.Object, leg_g: bpy.types.Object,
                         mats: dict[str, bpy.types.Material], col: bpy.types.Collection):
    """Build authentic A6M2 Model 21 inward-retracting main undercarriage (3.50 m track, 600x175 mm tyres).

    Replaces the overly long/wide donor struts with historically proportioned A6M2
    oleo struts, chrome lower pistons, scissor torque links, contoured outer strut
    fairing doors, inner belly wheel-bay covers, and 600x175 mm main tyres at
    X = +-1.750 m, Y = +0.580 m, bottom Z = -1.720 m (giving 0.27 m level prop tip
    clearance and authentic ~3.05 m three-point height).
    """
    for raw in (leg_d, leg_g):
        if raw is not None and raw.name in bpy.data.objects:
            bpy.data.objects.remove(raw, do_unlink=True)

    out = {}
    tyre_r = 0.300
    wh_z_bot = -1.720
    wh_z_ctr = wh_z_bot + tyre_r  # -1.420 m
    wh_y_ctr = 0.580
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        wh_x_ctr = sgn * 1.750
        top_x = sgn * 1.800
        top_z = -0.340
        # Main upper oleo cylinder + tapered lower chrome piston + axle + scissor link + retraction brace
        strut_parts = [
            cylinder_between(
                f"GearUpperOleo{side}",
                Vector((top_x, wh_y_ctr, top_z)),
                Vector((wh_x_ctr + sgn * 0.03, wh_y_ctr, -1.06)),
                0.056, col, vertices=14,
            ),
            cylinder_between(
                f"GearLowerPiston{side}",
                Vector((wh_x_ctr + sgn * 0.03, wh_y_ctr, -1.04)),
                Vector((wh_x_ctr + sgn * 0.04, wh_y_ctr, wh_z_ctr)),
                0.040, col, vertices=14,
            ),
            cylinder_between(
                f"GearAxle{side}",
                Vector((wh_x_ctr + sgn * 0.06, wh_y_ctr, wh_z_ctr)),
                Vector((wh_x_ctr - sgn * 0.06, wh_y_ctr, wh_z_ctr)),
                0.032, col, vertices=12,
            ),
            cylinder_between(
                f"GearDragBrace{side}",
                Vector((top_x - sgn * 0.12, wh_y_ctr - 0.18, top_z - 0.04)),
                Vector((wh_x_ctr + sgn * 0.03, wh_y_ctr, -0.88)),
                0.024, col, vertices=10,
            ),
            # Aft scissor torque link
            cylinder_between(
                f"GearScissorU{side}",
                Vector((wh_x_ctr + sgn * 0.03, wh_y_ctr - 0.05, -0.98)),
                Vector((wh_x_ctr + sgn * 0.03, wh_y_ctr - 0.14, -1.16)),
                0.015, col, vertices=8,
            ),
            cylinder_between(
                f"GearScissorL{side}",
                Vector((wh_x_ctr + sgn * 0.03, wh_y_ctr - 0.14, -1.16)),
                Vector((wh_x_ctr + sgn * 0.04, wh_y_ctr - 0.05, -1.32)),
                0.015, col, vertices=8,
            ),
        ]
        strut_obj = join_objects(strut_parts, f"GearStrut{side}", col)

        # Torus tyre (600x175 mm: outer radius 0.300 m, half-width 0.088 m)
        bm_t = bmesh.new()
        segs, ring_s = 28, 12
        r_maj, r_min = 0.212, 0.088
        rings = []
        for i in range(segs):
            th = i * 2.0 * math.pi / segs
            cy, cz = math.cos(th), math.sin(th)
            ring = []
            for j in range(ring_s):
                ph = j * 2.0 * math.pi / ring_s
                rr = r_maj + r_min * math.cos(ph)
                xx = wh_x_ctr + r_min * 0.98 * math.sin(ph)
                ring.append(bm_t.verts.new((xx, wh_y_ctr + rr * cy, wh_z_ctr + rr * cz)))
            rings.append(ring)
        for i in range(segs):
            r0, r1 = rings[i], rings[(i + 1) % segs]
            for j in range(ring_s):
                j1 = (j + 1) % ring_s
                bm_t.faces.new((r0[j], r1[j], r1[j1], r0[j1]))
        bmesh.ops.recalc_face_normals(bm_t, faces=bm_t.faces)
        m_tyre = bpy.data.meshes.new(f"GearWheel{side}_tyre")
        bm_t.to_mesh(m_tyre)
        bm_t.free()
        tyre_obj = bpy.data.objects.new(f"GearWheel{side}_tyre", m_tyre)
        col.objects.link(tyre_obj)
        set_smooth_shading(tyre_obj)

        hub_obj = cylinder(f"GearWheel{side}_hub", (wh_x_ctr, wh_y_ctr, wh_z_ctr), 0.145, 0.125, col, axis=(1, 0, 0), vertices=20)
        set_smooth_shading(hub_obj)

        # Contoured outer strut fairing door hugging the outside of the oleo leg + lower spats.
        # Do NOT attach inboard belly doors to GearMainL/R — swinging them around the wing trunnion
        # projects floating plates above the wing beside the cockpit. Stage 2 `art/aircraft/a6m2/gear.toml`
        # + `tools/blender/build_gear.py` builds the shipped airframe-hinged GearInnerDoorL/R (Spec 0136).
        outer_door = box(
            f"GearOuterDoor{side}",
            (wh_x_ctr + sgn * 0.088, wh_y_ctr - 0.01, -0.86),
            (0.022, 0.24, 0.92),
            col,
        )
        wheel_spat = box(
            f"GearWheelSpat{side}",
            (wh_x_ctr + sgn * 0.095, wh_y_ctr, wh_z_ctr + 0.05),
            (0.020, 0.42, 0.34),
            col,
        )
        door_obj = join_objects([outer_door, wheel_spat], f"GearDoor{side}", col)

        # Metallic Aotake wheel-well recess inside lower wing
        well_obj = box(f"GearWell_{side}", (sgn * 1.18, wh_y_ctr, -0.43), (1.06, 0.58, 0.04), col, mats["wheel_well"])
        ensure_box_uvs(well_obj)

        out[side] = (strut_obj, tyre_obj, hub_obj, door_obj, well_obj, Vector((wh_x_ctr, wh_y_ctr, wh_z_ctr)))
    return out


def build_tailwheel(mats: dict[str, bpy.types.Material], col: bpy.types.Collection):
    """Build articulated A6M2 retractable tailwheel fork, tyre, and hub at exact measured station."""
    tw_ctr = Vector((0.0, -5.420, -0.473))
    fork = cylinder_between("GearTail_fork", Vector((0.0, -5.36, -0.22)), tw_ctr, 0.022, col, vertices=10)
    tyre = cylinder("GearWheelTail_tyre", tw_ctr, 0.120, 0.075, col, axis=(1, 0, 0), vertices=20)
    hub = cylinder("GearWheelTail_hub", tw_ctr, 0.060, 0.082, col, axis=(1, 0, 0), vertices=16)
    set_smooth_shading(tyre)
    set_smooth_shading(hub)
    return fork, tyre, hub, tw_ctr


def strip_internal_cockpit_junk(fc: bpy.types.Object) -> None:
    """Remove leftover SolidWorks internal cockpit wall & centerline mirror faces from FuselageCenter."""
    bm = bmesh.new()
    bm.from_mesh(fc.data)
    bm.faces.ensure_lookup_table()
    visited: set[int] = set()
    del_faces: set[bmesh.types.BMFace] = set()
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
        pts = [v.co for f in comp for v in f.verts]
        mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        # Disconnected SolidWorks internal cockpit side walls strictly inside outer fuselage skin
        if max(abs(mn.x), abs(mx.x)) < 0.405 and mn.y > -0.62 and mx.y < 0.46 and mn.z > -0.35 and mx.z < 0.45:
            del_faces.update(comp)
    # Strictly internal SolidWorks centerline mirror-plane closing sheet at X = +0.004
    for f in bm.faces:
        if all(abs(v.co.x - 0.004) < 0.005 for v in f.verts):
            del_faces.add(f)
    if del_faces:
        bmesh.ops.delete(bm, geom=list(del_faces), context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        bm.to_mesh(fc.data)
        fc.data.update()
    bm.free()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--src", default=DEFAULT_SRC_GLB)
    parser.add_argument("--fast", action="store_true")
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    fast = args.fast or os.environ.get("AIRCRAFT_FAST", "0") == "1"

    src_glb = args.src if os.path.exists(args.src) else FALLBACK_SRC_GLB
    if not os.path.exists(src_glb):
        raise FileNotFoundError(f"Missing A6M2 donor GLB: {src_glb}")

    bpy.ops.wm.read_factory_settings(use_empty=True)
    col_ext = bpy.data.collections.new("Exterior")
    col_cock = bpy.data.collections.new("Cockpit")
    col_tmp = bpy.data.collections.new("Tmp")
    for c in (col_ext, col_cock, col_tmp):
        bpy.context.scene.collection.children.link(c)

    bpy.ops.import_scene.gltf(filepath=src_glb)
    for img in list(bpy.data.images):
        bpy.data.images.remove(img, do_unlink=True)
    for mat in list(bpy.data.materials):
        bpy.data.materials.remove(mat, do_unlink=True)

    pitch = math.radians(LEVEL_PITCH_DEG)
    R_base = Matrix.Rotation(math.radians(90.0), 4, "Z") @ Matrix.Rotation(pitch, 4, "Y")
    M_base = R_base @ Matrix.Translation((0.0, -RAW_CENTER_Y, 0.0))

    raw_meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    xs, ys = [], []
    for o in raw_meshes:
        mw = M_base @ o.matrix_world
        for v in o.data.vertices:
            p = mw @ v.co
            xs.append(p.x)
            ys.append(p.y)
    sx = TARGET_SPAN / (max(xs) - min(xs))
    sy = TARGET_LENGTH / (max(ys) - min(ys))
    S = Matrix.Diagonal((sx, sy, sx, 1.0))

    rotor_raw = bpy.data.objects["Rotor_Rotor_0"]
    M_pre = S @ M_base
    r_pts = [M_pre @ rotor_raw.matrix_world @ v.co for v in rotor_raw.data.vertices]
    sp_tip = max(r_pts, key=lambda p: p.y)
    tip_pts = [p for p in r_pts if p.y > sp_tip.y - 0.05]
    hub_x = sum(p.x for p in tip_pts) / len(tip_pts)
    hub_z = sum(p.z for p in tip_pts) / len(tip_pts)
    M_final = Matrix.Translation((-hub_x, -Y_COG_SHIFT, -hub_z)) @ M_pre

    named = {}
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

    corps = join_objects([named["Corps_Corps_0"], named["Corps_Corps_0.001"]], "CorpsAll", col_tmp)
    weld_and_orient(corps, dist=0.001, check_volume=False)

    bm = bmesh.new()
    bm.from_mesh(corps.data)
    bm.faces.ensure_lookup_table()
    to_del = []
    for f in bm.faces:
        c = f.calc_center_median()
        if abs(c.x) < 0.36 and -1.48 < c.y < 1.48 and c.z < -0.645:
            to_del.append(f)
            continue
        if abs(c.x) < 0.08 and -1.58 < c.y < -1.20 and c.z > 0.72:
            to_del.append(f)
            continue
        if abs(c.x) < 0.12 and -5.90 < c.y < -1.20 and c.z > 1.05 and c.y > -4.55:
            to_del.append(f)
            continue
        if abs(c.x) < 0.15 and -4.65 < c.y < -3.45 and c.z < -0.50:
            to_del.append(f)
            continue
        if abs(c.x) < 0.28 and c.y < -4.75 and c.z < -0.34:
            to_del.append(f)
            continue
        if c.x < -4.05 and c.y > 0.96:
            to_del.append(f)
            continue
        if abs(c.x) < 0.36 and -1.82 < c.y < 0.73 and -0.28 < c.z < 1.15:
            if abs(c.x) < 0.28 or c.z > 0.48:
                to_del.append(f)
                continue
        if c.y > 1.88 and math.hypot(c.x, c.z) < 0.43:
            to_del.append(f)
            continue
    if to_del:
        bmesh.ops.delete(bm, geom=to_del, context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(corps.data)
    bm.free()
    corps.data.update()

    belly_patch = box("BellyPatch", (0.0, 0.0, -0.605), (0.64, 2.75, 0.05), col_tmp)
    corps = join_objects([corps, belly_patch], "CorpsClean", col_tmp)

    decimate(corps, 0.34)
    weld_and_orient(corps, dist=0.0015, check_volume=False)
    orient_airframe_outward(corps)

    fin_all, corps_no_fin = split_by_face_pred(
        corps, "FinAll", "CorpsNoFin",
        lambda p, _f: p.y < -3.75 and abs(p.x) < 0.24 and p.z > 0.14,
        col_tmp,
    )
    fin_obj, rudder_obj = bisect_plane_split(
        fin_all,
        Vector((0.0, RUDDER_HINGE_Y, 0.90)),
        Vector((0.0, 1.0, 0.0)),
        "Fin", "Rudder", col_ext,
        cap_pos=False, cap_neg=False,
    )
    rudder_piv = Vector((0.0, RUDDER_HINGE_Y, 0.90))
    rudder_axis = Vector((0.0, 0.0, 1.0))
    rudder_obj.data.transform(Matrix.Translation(-rudder_piv))
    rudder_obj.data.update()
    rudder_obj.location = rudder_piv

    wings_raw, body_and_tail = split_by_face_pred(
        corps_no_fin, "WingsRaw", "BodyAndTail",
        lambda p, _f: abs(p.x) > 0.56 and -2.00 < p.y < 1.15,
        col_tmp,
    )
    hstab_raw, fuse_all = split_by_face_pred(
        body_and_tail, "HStabRaw", "FuseAll",
        lambda p, _f: abs(p.x) > 0.28 and p.y < -3.80 and -0.26 < p.z < 0.08,
        col_tmp,
    )

    mats = create_common_materials(TEX_DIR, "a6m2", load_airframe=False)
    mats["wheel_well"] = make_material("wheel_well_aotake", (0.10, 0.34, 0.40), metallic=0.65, roughness=0.34)
    mats["cockpit_dark"] = make_material("cockpit_mitsubishi_green", (0.14, 0.20, 0.12), metallic=0.12, roughness=0.65)
    mats["pilot_suit"] = make_material("pilot_suit", (0.22, 0.16, 0.10), metallic=0.0, roughness=0.82)
    mats["pilot_helmet"] = make_material("pilot_helmet", (0.18, 0.12, 0.08), metallic=0.0, roughness=0.65)

    wing_r, wing_l = bisect_plane_split(wings_raw, Vector((0, 0, 0)), Vector((1, 0, 0)), "WingR", "WingL", col_tmp)
    hstab_r, hstab_l = bisect_plane_split(hstab_raw, Vector((0, 0, 0)), Vector((1, 0, 0)), "HStabR", "HStabL", col_tmp)
    wing_l_env = duplicate_mesh(wing_l, "WingL_Env", col_tmp)
    wing_r_env = duplicate_mesh(wing_r, "WingR_Env", col_tmp)
    hstab_l_env = duplicate_mesh(hstab_l, "HStabL_Env", col_tmp)
    hstab_r_env = duplicate_mesh(hstab_r, "HStabR_Env", col_tmp)

    ail_l_yr, ail_l_yt = chord_fraction_hinge([wing_l_env], side=-1, x_root=2.98, x_tip=5.52, fraction=0.74, y_probe=0.0)
    ail_r_yr, ail_r_yt = chord_fraction_hinge([wing_r_env], side=+1, x_root=2.98, x_tip=5.52, fraction=0.74, y_probe=0.0)
    flp_l_yr, flp_l_yt = chord_fraction_hinge([wing_l_env], side=-1, x_root=0.66, x_tip=2.92, fraction=0.78, y_probe=0.0)
    flp_r_yr, flp_r_yt = chord_fraction_hinge([wing_r_env], side=+1, x_root=0.66, x_tip=2.92, fraction=0.78, y_probe=0.0)
    el_l_yr, el_l_yt = chord_fraction_hinge([hstab_l_env], side=-1, x_root=0.36, x_tip=2.15, fraction=0.62, y_probe=-5.05)
    el_r_yr, el_r_yt = chord_fraction_hinge([hstab_r_env], side=+1, x_root=0.36, x_tip=2.15, fraction=0.62, y_probe=-5.05)

    surf_ail_l = rebuild_trailing_surface(
        "AileronL", -1, 2.98, 5.52, ail_l_yr, ail_l_yt,
        [wing_l], [wing_l_env], col_ext, mats["airframe"],
    )
    surf_ail_r = rebuild_trailing_surface(
        "AileronR", +1, 2.98, 5.52, ail_r_yr, ail_r_yt,
        [wing_r], [wing_r_env], col_ext, mats["airframe"],
    )
    surf_flp_l = rebuild_trailing_surface(
        "FlapL", -1, 0.66, 2.92, flp_l_yr, flp_l_yt,
        [wing_l], [wing_l_env], col_ext, mats["airframe"],
    )
    surf_flp_r = rebuild_trailing_surface(
        "FlapR", +1, 0.66, 2.92, flp_r_yr, flp_r_yt,
        [wing_r], [wing_r_env], col_ext, mats["airframe"],
    )
    surf_el_l = rebuild_trailing_surface(
        "ElevatorL", -1, 0.36, 2.15, el_l_yr, el_l_yt,
        [hstab_l], [hstab_l_env], col_ext, mats["airframe"],
    )
    surf_el_r = rebuild_trailing_surface(
        "ElevatorR", +1, 0.36, 2.15, el_r_yr, el_r_yt,
        [hstab_r], [hstab_r_env], col_ext, mats["airframe"],
    )

    wing_main = join_objects(
        [wing_l, wing_r, surf_ail_l.cove, surf_ail_r.cove, surf_flp_l.cove, surf_flp_r.cove],
        "WingsStatic", col_tmp,
    )
    stab_obj = join_objects([hstab_l, hstab_r, surf_el_l.cove, surf_el_r.cove], "HStabStatic", col_tmp)

    f_front, f_mid_aft = bisect_plane_split(
        fuse_all, Vector((0, FUSE_CUT_FWD_Y, 0)), Vector((0, 1, 0)),
        "FuselageFront", "FuseMidAft", col_tmp,
    )
    for c in list(f_front.users_collection):
        c.objects.unlink(f_front)
    col_ext.objects.link(f_front)
    f_center, f_rear = bisect_plane_split(
        f_mid_aft, Vector((0, FUSE_CUT_AFT_Y, 0)), Vector((0, 1, 0)),
        "FuselageCenter", "FuselageRear", col_ext,
    )
    strip_internal_cockpit_junk(f_center)

    rotor_obj = named["Rotor_Rotor_0"]
    decimate(rotor_obj, 0.25)
    weld_and_orient(rotor_obj, dist=0.001, check_volume=False)
    r_mn, r_mx = obj_bbox(rotor_obj)
    prop_hub = Vector((0.0, 0.5 * (r_mn.y + r_mx.y), 0.0))
    spinner_obj, prop_blades = split_by_face_pred(
        rotor_obj, "Spinner", "PropellerBlades",
        lambda p, _f: math.hypot(p.x, p.z) < 0.235,
        col_ext,
    )
    cur_r = max(math.hypot(v.co.x, v.co.z) for v in prop_blades.data.vertices)
    blade_scale = PROP_RADIUS_M / max(0.5, cur_r)
    for v in prop_blades.data.vertices:
        v.co.x *= blade_scale
        v.co.z *= blade_scale
    prop_blades.data.update()

    can_raw = named["Verriere_Verriere_0"]
    decimate(can_raw, 0.22)
    deduplicate_double_walled_glass(can_raw)
    canopy_ws_glass, can_mid_aft = bisect_plane_split(
        can_raw, Vector((0, CANOPY_WS_BOW_Y, 0.7)), Vector((0, 1, 0)),
        "Canopy", "CanMidAft", col_tmp,
    )
    for c in list(canopy_ws_glass.users_collection):
        c.objects.unlink(canopy_ws_glass)
    col_ext.objects.link(canopy_ws_glass)
    canopy_hood_glass, canopy_rear_glass = bisect_plane_split(
        can_mid_aft, Vector((0, CANOPY_HOOD_AFT_Y, 0.7)), Vector((0, 1, 0)),
        "CanopyHoodGlass", "RearCanopyGlass", col_ext,
    )
    ws_frame_mesh = build_canopy_frames(canopy_ws_glass, [0.71, 0.45, CANOPY_WS_BOW_Y + 0.008], "WindscreenFrame", col_ext)
    hood_frame_mesh = build_canopy_frames(canopy_hood_glass, [CANOPY_WS_BOW_Y - 0.01, -0.06, -0.33, CANOPY_HOOD_AFT_Y + 0.01], "CanopyHoodFrame", col_ext)
    rear_frame_mesh = build_canopy_frames(canopy_rear_glass, [CANOPY_HOOD_AFT_Y - 0.01, -0.92, -1.24, -1.55, -1.78], "RearCanopyFrame", col_ext)

    build_exterior_hardware(mats, col_ext)

    gear_data = build_main_gear_pair(named["Leg d_Leg d_0"], named["Leg g_Leg g_0"], mats, col_ext)
    tw_fork, tw_tyre, tw_hub, tw_ctr = build_tailwheel(mats, col_ext)

    set_tag_attribute(wing_main, 1)
    set_tag_attribute(stab_obj, 5)
    ext_static = join_objects([wing_main, stab_obj], "ExteriorStatic", col_ext)

    door_l = gear_data["L"][3]
    door_r = gear_data["R"][3]
    for o, t in (
        (f_front, 0), (f_center, 0), (f_rear, 0),
        (surf_ail_l.obj, 2), (surf_ail_r.obj, 2),
        (surf_el_l.obj, 2), (surf_el_r.obj, 2), (rudder_obj, 2),
        (surf_flp_l.obj, 8), (surf_flp_r.obj, 8),
        (spinner_obj, 3),
        (ws_frame_mesh, 4), (hood_frame_mesh, 4), (rear_frame_mesh, 4),
        (door_l, 6), (door_r, 6),
        (fin_obj, 7),
    ):
        set_tag_attribute(o, t)

    painted = [
        f_front, f_center, f_rear, ext_static, fin_obj,
        surf_ail_l.obj, surf_ail_r.obj, surf_flp_l.obj, surf_flp_r.obj,
        surf_el_l.obj, surf_el_r.obj, rudder_obj,
        spinner_obj, ws_frame_mesh, hood_frame_mesh, rear_frame_mesh,
        door_l, door_r,
    ]
    # Delete all temporary meshes BEFORE Cycles AO bake so overlapping staging shells never marble AO!
    for o in list(col_tmp.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(col_tmp)
    col_tmp = None

    if not fast:
        pack_shared_uv_atlas(painted, margin=0.0025)
        bake_buffers_and_ao(painted, CACHE_DIR, TEX_DIR, "a6m2", size=4096, ao_size=1024, ao_samples=24)
        subprocess.check_call(["python3", SKIN_SCRIPT, CACHE_DIR, TEX_DIR])
        mats = create_common_materials(TEX_DIR, "a6m2", load_airframe=True)
        mats["wheel_well"] = make_material("wheel_well_aotake", (0.10, 0.34, 0.40), metallic=0.65, roughness=0.34)
        mats["cockpit_dark"] = make_material("cockpit_mitsubishi_green", (0.14, 0.20, 0.12), metallic=0.12, roughness=0.65)
        mats["pilot_suit"] = make_material("pilot_suit", (0.22, 0.16, 0.10), metallic=0.0, roughness=0.82)
        mats["pilot_helmet"] = make_material("pilot_helmet", (0.18, 0.12, 0.08), metallic=0.0, roughness=0.65)
    else:
        for o in painted:
            ensure_box_uvs(o)

    for o in painted:
        apply_material(o, mats["airframe"])
    for o in (canopy_ws_glass, canopy_hood_glass, canopy_rear_glass):
        apply_material(o, mats["glass"])
        ensure_box_uvs(o)
    apply_material(prop_blades, mats["prop_blade"])
    ensure_box_uvs(prop_blades)

    prop_root = empty_node("Propeller", prop_hub, col_ext)
    repivot_and_parent(spinner_obj, prop_hub, prop_root)
    repivot_and_parent(prop_blades, prop_hub, prop_root)

    hood_piv = obj_center(canopy_hood_glass)
    ch_root = empty_node("CanopyHood", hood_piv, col_ext)
    repivot_and_parent(canopy_hood_glass, hood_piv, ch_root)
    repivot_and_parent(hood_frame_mesh, hood_piv, ch_root)

    wheel_report = {}
    wells = []
    for side in ("L", "R"):
        strut, tyre, hub, door, well, wh_piv = gear_data[side]
        wells.append(well)
        apply_material(strut, mats["metal_strut"])
        apply_material(tyre, mats["tyre"])
        apply_material(hub, mats["metal_hub"])
        for o in (strut, tyre, hub):
            ensure_box_uvs(o)
        top_piv = Vector((wh_piv.x, wh_piv.y, -0.38))
        asm = empty_node(f"GearAssembly{side}", top_piv, col_ext)
        mg = empty_node(f"GearMain{side}", top_piv, col_ext, parent=asm)
        ol = empty_node(f"GearOleo{side}", top_piv, col_ext, parent=mg)
        pi = empty_node(f"GearOleoPiston{side}", wh_piv, col_ext, parent=ol)
        wh = empty_node(f"GearWheel{side}", wh_piv, col_ext, parent=pi)
        th = empty_node(f"GearTyreHub{side}", wh_piv, col_ext, parent=wh)
        repivot_and_parent(strut, top_piv, mg)
        repivot_and_parent(door, top_piv, mg)
        repivot_and_parent(tyre, wh_piv, th)
        repivot_and_parent(hub, wh_piv, th)
        mn_w, mx_w = obj_bbox(tyre)
        wheel_report[f"main_{side}"] = {
            "center_B": [round(v, 4) for v in wh_piv],
            "bottom_z_B": round(mn_w.z, 4),
            "ry": round(0.5 * (mx_w.y - mn_w.y), 4),
            "rz": round(0.5 * (mx_w.z - mn_w.z), 4),
        }
    join_objects(wells, "ExteriorGearBay_wheel_well", col_ext)

    apply_material(tw_fork, mats["metal_strut"])
    apply_material(tw_tyre, mats["tyre"])
    apply_material(tw_hub, mats["metal_hub"])
    for o in (tw_fork, tw_tyre, tw_hub):
        ensure_box_uvs(o)
    tw_top = Vector((0.0, tw_ctr.y + 0.06, -0.22))
    twa = empty_node("GearAssemblyTail", tw_top, col_ext)
    twm = empty_node("GearTail", tw_top, col_ext, parent=twa)
    tww = empty_node("GearWheelTail", tw_ctr, col_ext, parent=twm)
    twh = empty_node("GearTyreHubTail", tw_ctr, col_ext, parent=tww)
    repivot_and_parent(tw_fork, tw_top, twm)
    repivot_and_parent(tw_tyre, tw_ctr, twh)
    repivot_and_parent(tw_hub, tw_ctr, twh)
    mn_tw, mx_tw = obj_bbox(tw_tyre)
    wheel_report["tail"] = {
        "center_B": [round(v, 4) for v in tw_ctr],
        "bottom_z_B": round(mn_tw.z, 4),
        "ry": round(0.5 * (mx_tw.y - mn_tw.y), 4),
        "rz": round(0.5 * (mx_tw.z - mn_tw.z), 4),
    }

    ci_root = empty_node("CockpitInterior", (0.0, -0.35, 0.40), col_cock)
    empty_node("CockpitStatic", (0.0, -0.35, 0.40), col_cock, parent=ci_root)
    build_exterior_cockpit_legacy(mats, col_ext)
    fb_floor = add_fallback_floor(col_cock, mats, center=(0.0, -0.35, -0.05), size=(0.48, 1.05, 0.03))
    add_needle_stubs(col_cock, mats, origin=(0.0, 0.16, 0.48))
    # Parent legacy FallbackFloor & Needle* stubs cleanly under CockpitInterior so hero cockpit hides them
    ci_loc = ci_root.location.copy()
    for stub in (fb_floor, *(bpy.data.objects.get(n) for n in (
        "NeedleAirspeed", "NeedleAltimeter", "NeedleCoolant",
        "NeedleFuel", "NeedleManifold", "NeedleOil", "NeedleRpm",
    ))):
        if stub is not None and stub.parent is None:
            wpos = stub.matrix_world.translation.copy()
            stub.parent = ci_root
            stub.location = wpos - ci_loc
    empty_node("DamageSmokeAnchor", (0.0, 1.75, 0.06), col_ext)

    if col_tmp is not None:
        for o in list(col_tmp.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(col_tmp)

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
            if o.parent is None and (o.rotation_euler != Vector((0, 0, 0)) or o.scale != Vector((1, 1, 1))):
                bpy.ops.object.select_all(action="DESELECT")
                o.select_set(True)
                bpy.context.view_layer.objects.active = o
                bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

    os.makedirs(os.path.dirname(OUT_BLEND), exist_ok=True)
    if not fast:
        close_skin()
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    export_aircraft_glb(OUT_GLB)

    kin = {
        "AileronL": {"godot_axis": godot_axis(surf_ail_l.axis), "pivot_B": [round(v, 4) for v in surf_ail_l.pivot]},
        "AileronR": {"godot_axis": godot_axis(surf_ail_r.axis), "pivot_B": [round(v, 4) for v in surf_ail_r.pivot]},
        "FlapL": {"godot_axis": godot_axis(surf_flp_l.axis), "pivot_B": [round(v, 4) for v in surf_flp_l.pivot]},
        "FlapR": {"godot_axis": godot_axis(surf_flp_r.axis), "pivot_B": [round(v, 4) for v in surf_flp_r.pivot]},
        "ElevatorL": {"godot_axis": godot_axis(surf_el_l.axis), "pivot_B": [round(v, 4) for v in surf_el_l.pivot]},
        "ElevatorR": {"godot_axis": godot_axis(surf_el_r.axis), "pivot_B": [round(v, 4) for v in surf_el_r.pivot]},
        "Rudder": {"godot_axis": godot_axis(rudder_axis), "pivot_B": [round(v, 4) for v in rudder_piv]},
        "Propeller": {"hub_B": [round(v, 4) for v in prop_hub]},
        "wheels": wheel_report,
    }
    print("[a6m2] KINEMATICS=" + json.dumps(kin))

    mn_all = Vector((1e9, 1e9, 1e9))
    mx_all = Vector((-1e9, -1e9, -1e9))
    tris = 0
    for o in bpy.data.objects:
        if o.type == "MESH" and len(o.data.vertices) > 0:
            mn, mx = obj_bbox(o)
            for i in range(3):
                mn_all[i] = min(mn_all[i], mn[i])
                mx_all[i] = max(mx_all[i], mx[i])
            o.data.calc_loop_triangles()
            tris += len(o.data.loop_triangles)
    d = mx_all - mn_all
    print(f"[a6m2] FINAL BBOX: span={d.x:.4f} m, len={d.y:.4f} m, h={d.z:.4f} m, tris={tris:,}")
    print(f"[a6m2] BBOX min={tuple(round(v, 4) for v in mn_all)} max={tuple(round(v, 4) for v in mx_all)}")


if __name__ == "__main__":
    main()
