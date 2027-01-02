"""Build the photoreal Aichi D3A1 Model 11 ("Val", `d3a1`) exterior from CC0 1.0 donor GLB.

Adapts the unpacked CC0 1.0 donor ("Aichi D3A1 Type 99 Carrier Bomber — AI-208"
by mgg8 / airmuseums.co.uk, Sketchfab `de101e23e4e044b2909135416d8755d8`,
SHA-256 `62c1394c154063b7`) into the Iron Skies Blender datum (+Y nose,
+X starboard, +Z up, CoG at origin, thrust axis Z = 0.000 m, exact 14.360 m
span x 10.200 m length):
- Strips 100% of bundled materials, embedded textures, UVs, 6 floating 3D
  Hinomaru discs, 12 floating 3D `AI-208` fin letters, raw donor cockpit
  placeholders, static dive-brake panels (animated dynamically at runtime by
  `AircraftVisual.BombBay.cs`), raw donor wheels, and the baked-in static
  250 kg belly bomb (mounted dynamically via `loadouts.json`).
- Rotates Rz(180 deg) then levels -11.4485 deg from three-point ground stance
  to flight datum, aligns thrust axis to Z = 0 and CoG to origin, and normalizes
  to published 14.360 m span x 10.200 m length.
- Rescales the 3-blade Sumitomo-Hamilton propeller (`Propeller` -> `Spinner` +
  `PropellerBlades`) to exact published 3.100 m diameter (R = 1.550 m).
- Slices watertight `FuselageFront`/`FuselageCenter`/`FuselageRear`, `Fin`, and
  exact plane-bisected zero-pivot `AileronL/R`, `FlapL/R`, `ElevatorL/R`, and
  vertical sternpost `Rudder` with sealed coves (`Pivot = Vec3F.Zero`).
- Preserves painted fixed main wheel spats & trouser leg fairings inside
  `ExteriorStatic` (tag 6) with clean bottom wheel cavities so Stage 2
  `art/aircraft/d3a1/gear.toml` + `tools/blender/build_gear.py` builds the
  fixed spatted undercarriage & tailwheel rig cleanly.
- Splits tandem greenhouse canopy into `Canopy` (`WindscreenFrame`), sliding
  `CanopyHood` (`CanopyHoodGlass` + `CanopyHoodFrame`), exterior-only
  `CanopyFrameLegacy` (telescopic dive sight), and `ExteriorHideCap_rear`
  (`RearCanopyGlass`, `RearCanopyFrame`, `RearGunStatic`) so switching to the
  rear gunner station hides the folded aft canopy and static rear MG cleanly.
- Packs unified 4K `UVMap`, bakes world pos/nrm/tag + Cycles AO, synthesizes
  100% original Protected ADR-0015 December 1941 IJN Akagi `AI-208` J3 Ameiro
  4K PBR skin, closes skin holes (`close_skin`), and exports
  `game/assets/aircraft/d3a1/model/d3a1_lod0.glb` + `art/aircraft/d3a1/d3a1.blend`.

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

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aircraft_common import (  # noqa: E402
    box,
    cylinder,
    cylinder_between,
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
_XDG_CACHE = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
DEFAULT_SRC_GLB = os.path.join(
    _XDG_CACHE,
    "iron-skies/sketchfab-ww2-airwar-20270102/unpacked/d3a1_unpacked.glb",
)
OUT_GLB = os.path.join(ROOT, "game/assets/aircraft/d3a1/model/d3a1_lod0.glb")
OUT_BLEND = os.path.join(ROOT, "art/aircraft/d3a1/d3a1.blend")
TEX_DIR = os.path.join(ROOT, "game/assets/aircraft/d3a1/model/textures")
CACHE_DIR = os.path.join(_XDG_CACHE, "iron-skies/d3a1/skin_bake")
SKIN_SCRIPT = os.path.join(ROOT, "tools/blender/build_d3a1_skin.py")

# Published Aichi D3A1 Model 11 geometry
TARGET_SPAN = 14.360
TARGET_LENGTH = 10.200
LEVEL_PITCH_DEG = 11.4485
Y_COG_SHIFT = 2.500
Z_THRUST_RAW = 1.4630
PROP_RADIUS_M = 1.550  # 3.10 m 3-blade Sumitomo-Hamilton constant-speed propeller

# Canopy & fuselage cockpit cut stations (Blender +Y forward, CoG at origin)
CANOPY_WS_BOW_Y = 0.168
CANOPY_HOOD_AFT_Y = -0.692
FUSE_CUT_FWD_Y = 0.560
FUSE_CUT_AFT_Y = -2.140
RUDDER_HINGE_Y = -6.450


def obj_bbox(o: bpy.types.Object | None) -> tuple[Vector, Vector]:
    if o is None or o.type != "MESH" or len(o.data.vertices) == 0:
        return Vector((0, 0, 0)), Vector((0, 0, 0))
    pts = [o.matrix_world @ v.co for v in o.data.vertices]
    return (
        Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
        Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))),
    )


def obj_center(o: bpy.types.Object) -> Vector:
    mn, mx = obj_bbox(o)
    return 0.5 * (mn + mx)


def ensure_box_uvs(o: bpy.types.Object, scale: float = 0.6) -> None:
    me = o.data
    if not me.uv_layers:
        me.uv_layers.new(name="UVMap")
    uv_layer = me.uv_layers.active.data
    for poly in me.polygons:
        n = poly.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for li in poly.loop_indices:
            v = me.vertices[me.loops[li].vertex_index].co
            if az >= ax and az >= ay:
                uv_layer[li].uv = (v.x * scale, v.y * scale)
            elif ax >= ay:
                uv_layer[li].uv = (v.y * scale, v.z * scale)
            else:
                uv_layer[li].uv = (v.x * scale, v.z * scale)


def decimate(o: bpy.types.Object, ratio: float) -> None:
    if ratio >= 0.995 or len(o.data.polygons) < 40:
        return
    mod = o.modifiers.new("Dec", "DECIMATE")
    mod.ratio = ratio
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.modifier_apply(modifier=mod.name)


def weld_and_orient(o: bpy.types.Object, dist: float = 0.0012, recalc: bool = True) -> None:
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=dist)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_area() < 1e-10], context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    if recalc and bm.faces:
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()


def orient_airframe_outward(o: bpy.types.Object) -> None:
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.faces.ensure_lookup_table()
    visited = set()
    for seed in bm.faces:
        if seed in visited:
            continue
        comp = []
        stack = [seed]
        visited.add(seed)
        while stack:
            f = stack.pop()
            comp.append(f)
            for e in f.edges:
                for nf in e.link_faces:
                    if nf not in visited:
                        visited.add(nf)
                        stack.append(nf)
        bmesh.ops.recalc_face_normals(bm, faces=comp)
        if len(comp) < 4:
            continue
        xs = [v.co.x for f in comp for v in f.verts]
        ys = [v.co.y for f in comp for v in f.verts]
        zs = [v.co.z for f in comp for v in f.verts]
        ctr = Vector((0.5 * (min(xs) + max(xs)), 0.5 * (min(ys) + max(ys)), 0.5 * (min(zs) + max(zs))))
        score = sum((f.calc_center_median() - ctr).dot(f.normal) * f.calc_area() for f in comp)
        if score < 0.0:
            bmesh.ops.reverse_faces(bm, faces=comp)
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()


def bisect_plane_split(
    src: bpy.types.Object,
    plane_co: Vector,
    plane_no: Vector,
    pos_name: str,
    neg_name: str,
    col: bpy.types.Collection,
    cap_pos: bool = True,
    cap_neg: bool = True,
) -> tuple[bpy.types.Object, bpy.types.Object]:
    out = []
    for nm, clear_inner, clear_outer, do_cap in (
        (pos_name, True, False, cap_pos),
        (neg_name, False, True, cap_neg),
    ):
        bm = bmesh.new()
        bm.from_mesh(src.data)
        bmesh.ops.bisect_plane(
            bm,
            geom=list(bm.verts) + list(bm.edges) + list(bm.faces),
            dist=1e-4,
            plane_co=plane_co,
            plane_no=plane_no,
            clear_inner=clear_inner,
            clear_outer=clear_outer,
        )
        if do_cap:
            open_edges = [
                e for e in bm.edges
                if e.is_boundary and all(abs((v.co - plane_co).dot(plane_no)) < 2e-3 for v in e.verts)
            ]
            if open_edges:
                try:
                    res = bmesh.ops.contextual_create(bm, geom=open_edges)
                    for nf in res.get("faces", []):
                        want = -plane_no if clear_inner else plane_no
                        if nf.normal.dot(want) < 0:
                            nf.normal_flip()
                except Exception:
                    pass
        me = bpy.data.meshes.new(nm)
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new(nm, me)
        col.objects.link(ob)
        set_smooth_shading(ob)
        out.append(ob)
    bpy.data.objects.remove(src, do_unlink=True)
    return out[0], out[1]


def extract_islands(
    src: bpy.types.Object,
    col: bpy.types.Collection,
    prefix: str,
) -> list[tuple[bpy.types.Object, int, Vector, Vector]]:
    """Split a mesh object into connected-component objects with (obj, nfaces, min, max)."""
    bm = bmesh.new()
    bm.from_mesh(src.data)
    bm.faces.ensure_lookup_table()
    visited = set()
    comps = []
    for seed in bm.faces:
        if seed in visited:
            continue
        comp = []
        stack = [seed]
        visited.add(seed)
        while stack:
            f = stack.pop()
            comp.append(f)
            for v in f.verts:
                for nf in v.link_faces:
                    if nf not in visited:
                        visited.add(nf)
                        stack.append(nf)
        comps.append(comp)
    comps.sort(key=len, reverse=True)

    results = []
    for idx, comp in enumerate(comps):
        sub = bmesh.new()
        vmap = {}
        for f in comp:
            nvs = []
            for v in f.verts:
                nv = vmap.get(v.index)
                if nv is None:
                    nv = sub.verts.new(v.co)
                    vmap[v.index] = nv
                nvs.append(nv)
            try:
                sub.faces.new(nvs)
            except ValueError:
                pass
        me = bpy.data.meshes.new(f"{prefix}_{idx:03d}")
        sub.to_mesh(me)
        sub.free()
        ob = bpy.data.objects.new(f"{prefix}_{idx:03d}", me)
        col.objects.link(ob)
        mn, mx = obj_bbox(ob)
        results.append((ob, len(comp), mn, mx))
    bm.free()
    bpy.data.objects.remove(src, do_unlink=True)
    return results


def deduplicate_double_walled_glass(o: bpy.types.Object) -> None:
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.faces.ensure_lookup_table()
    visited = set()
    comps = []
    for seed in bm.faces:
        if seed in visited:
            continue
        comp = []
        stack = [seed]
        visited.add(seed)
        while stack:
            f = stack.pop()
            comp.append(f)
            for e in f.edges:
                for nf in e.link_faces:
                    if nf not in visited:
                        visited.add(nf)
                        stack.append(nf)
        comps.append(comp)
    if len(comps) >= 2:
        # Keep only outer shells if inner duplicated wall exists
        to_del = []
        for comp in comps:
            ctr = Vector((0.0, -0.75, 0.35))
            score = sum((f.calc_center_median() - ctr).dot(f.normal) * f.calc_area() for f in comp)
            if score < 0.0 and len(comps) > 1:
                to_del.extend(comp)
        if to_del and len(to_del) < len(bm.faces):
            bmesh.ops.delete(bm, geom=to_del, context="FACES")
            bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    # Ensure outward facing from cockpit interior centerline
    ctr_ref = Vector((0.0, -0.75, 0.30))
    for f in bm.faces:
        if (f.calc_center_median() - ctr_ref).dot(f.normal) < 0.0:
            f.normal_flip()
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()
    set_smooth_shading(o)


def is_thin_floating_decal(mn: Vector, mx: Vector, nfaces: int) -> bool:
    """Detect floating 3D Hinomaru discs and AI-208 fin lettering polygons."""
    sz = mx - mn
    cx, cy, cz = 0.5 * (mn.x + mx.x), 0.5 * (mn.y + mx.y), 0.5 * (mn.z + mx.z)
    # 1. Floating wing Hinomaru discs (upper/lower outer wings, flat Z, ~1.4-1.5 m dia, ~92 faces)
    if abs(cx) > 3.5 and -1.2 < cy < 0.6 and sz.x > 0.8 and sz.y > 0.8 and sz.z < 0.25:
        return True
    # 2. Floating fuselage Hinomaru discs (aft flanks, |x| ~ 0.25..0.55, y ~ -4.5..-2.2, curved X <= 0.22)
    if 0.20 < abs(cx) < 0.65 and -4.55 < cy < -2.20 and -0.55 < cz < 0.55 and sz.x < 0.22 and sz.y > 0.35 and sz.z > 0.35:
        return True
    # 3. Floating 3D 'AI-208' fin letters on both sides of vertical fin (y < -4.8, z > 0.4, thin X)
    if abs(cx) < 0.22 and cy < -4.80 and cz > 0.35 and sz.x < 0.04 and sz.y < 0.55 and sz.z < 0.55:
        return True
    return False


def is_static_belly_bomb(mn: Vector, mx: Vector) -> bool:
    """Detect baked-in static 250 kg belly bomb + sway pads (replaced by dynamic stores.json)."""
    cx, cy, cz = 0.5 * (mn.x + mx.x), 0.5 * (mn.y + mx.y), 0.5 * (mn.z + mx.z)
    # Main bomb body, tail cone, fins, nose fuze, sway pads sit below belly z < -0.68, |x| < 0.35, -1.6 < y < 0.9
    if abs(cx) < 0.36 and -1.65 < cy < 0.95 and cz < -0.76:
        return True
    # Bomb fins/sway pads slightly higher up to -0.69 near centerline (keep trapeze brackets at |x|~0.13, z~-0.66)
    if abs(cx) < 0.24 and -1.55 < cy < -0.75 and cz < -0.66:
        return True
    return False


def is_donor_wheel_part(mn: Vector, mx: Vector) -> bool:
    """Detect raw donor main & tail tyres/hubs/forks (replaced cleanly by Stage 2 gear.toml)."""
    cx, cy, cz = 0.5 * (mn.x + mx.x), 0.5 * (mn.y + mx.y), 0.5 * (mn.z + mx.z)
    # Main wheels inside spats (|x| ~ 1.50..1.85, y ~ 0.35..1.30, z < -1.30)
    if 1.40 < abs(cx) < 1.95 and 0.30 < cy < 1.35 and cz < -1.32:
        return True
    # Tailwheel & tail fork (|x| < 0.20, y < -6.10, z < -0.22)
    if abs(cx) < 0.22 and -6.75 < cy < -6.05 and cz < -0.22:
        return True
    return False


def is_donor_dive_brake_panel(mn: Vector, mx: Vector) -> bool:
    """Detect static donor underwing dive brake panels & struts (animated by AircraftVisual.BombBay.cs)."""
    cx, cy, cz = 0.5 * (mn.x + mx.x), 0.5 * (mn.y + mx.y), 0.5 * (mn.z + mx.z)
    if 2.35 < abs(cx) < 4.30 and -0.65 < cy < 0.05 and -0.80 < cz < -0.28:
        return True
    return False


def is_donor_cockpit_junk(mn: Vector, mx: Vector, nfaces: int) -> bool:
    """Detect raw donor cockpit tub/seats/sticks/panels inside fuselage bay."""
    cx, cy, cz = 0.5 * (mn.x + mx.x), 0.5 * (mn.y + mx.y), 0.5 * (mn.z + mx.z)
    # Raw cockpit floor/bulkhead box & interior seats/controls inside -2.05 < y < 0.45, z < 0.62, |x| < 0.40
    if abs(cx) < 0.42 and -2.08 < cy < 0.46 and -0.45 < cz < 0.58:
        # Preserve canopy longitudinal rails/sills (near |x| ~ 0.32..0.38 and z ~ 0.42..0.56 with long Y span)
        sz = mx - mn
        if abs(cx) > 0.26 and cz > 0.38 and sz.y > 0.55 and sz.x < 0.09 and sz.z < 0.14:
            return False
        # Preserve canopy bows (arched Z > 0.55 max)
        if mx.z > 0.72 and sz.x > 0.42:
            return False
        return True
    return False


def is_canopy_frame_part(mn: Vector, mx: Vector) -> bool:
    """Detect tandem greenhouse canopy bows, longitudinal rails, tracks, and windscreen mullions."""
    cx, cy, cz = 0.5 * (mn.x + mx.x), 0.5 * (mn.y + mx.y), 0.5 * (mn.z + mx.z)
    sz = mx - mn
    if -2.12 < cy < 0.56 and abs(cx) < 0.42 and mx.z > 0.42 and mn.z > 0.32:
        # Exclude telescopic dive sight (centered X, runs forward to y > 0.55)
        if abs(cx) < 0.08 and mx.y > 0.54 and cz > 0.68:
            return False
        # Exclude dorsal radio mast (z > 1.05) and radio wire (runs to y < -3.0)
        if mx.z > 1.04 or mn.y < -2.30:
            return False
        # Exclude rear Type 92 MG & ring mount (y < -1.40 and |x| < 0.24, z ~ 0.52..0.84)
        if abs(cx) < 0.24 and cy < -1.42 and mx.z < 0.88 and sz.x < 0.40:
            return False
        return True
    return False


def is_exterior_telescopic_sight(mn: Vector, mx: Vector) -> bool:
    cx, cy, cz = 0.5 * (mn.x + mx.x), 0.5 * (mn.y + mx.y), 0.5 * (mn.z + mx.z)
    return abs(cx) < 0.12 and 0.10 < cy < 1.10 and 0.65 < cz < 0.90


def is_exterior_rear_gun(mn: Vector, mx: Vector) -> bool:
    cx, cy, cz = 0.5 * (mn.x + mx.x), 0.5 * (mn.y + mx.y), 0.5 * (mn.z + mx.z)
    sz = mx - mn
    return abs(cx) < 0.25 and -2.55 < cy < -1.38 and 0.48 < cz < 0.86 and sz.x < 0.40 and mx.z < 0.90


def is_propeller_part(mn: Vector, mx: Vector) -> tuple[bool, bool]:
    """Return (is_prop, is_spinner)."""
    cx, cy, cz = 0.5 * (mn.x + mx.x), 0.5 * (mn.y + mx.y), 0.5 * (mn.z + mx.z)
    sz = mx - mn
    if cy > 2.28:
        r_max = max(abs(mn.x), abs(mx.x), abs(mn.z), abs(mx.z))
        if abs(cx) < 0.08 and abs(cz) < 0.08 and r_max < 0.38 and mx.y > 2.75:
            return True, True
        return True, False
    return False, False


def is_exhaust_pipe(mn: Vector, mx: Vector) -> bool:
    cx, cy, cz = 0.5 * (mn.x + mx.x), 0.5 * (mn.y + mx.y), 0.5 * (mn.z + mx.z)
    # Six Kinsei 44 collector exhaust stubs emerging around cowl trailing edge
    return 1.05 < cy < 1.80 and 0.25 < abs(cx) < 0.78 and -0.68 < cz < 0.35 and (mx - mn).y < 0.60


def carve_cockpit_opening(f_center: bpy.types.Object) -> None:
    """Open the tandem cockpit top deck inside the canopy footprint cleanly so hero cockpit sits inside."""
    bm = bmesh.new()
    bm.from_mesh(f_center.data)
    to_del = []
    for f in bm.faces:
        c = f.calc_center_median()
        if abs(c.x) < 0.31 and -2.02 < c.y < 0.44 and c.z > 0.38:
            # Drop only top deck faces inside the canopy sill opening
            if f.normal.z > 0.35 or c.z > 0.50:
                to_del.append(f)
    if to_del:
        bmesh.ops.delete(bm, geom=to_del, context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(f_center.data)
    bm.free()
    f_center.data.update()


def build_stage1_gear(mats: dict, col_ext: bpy.types.Collection) -> dict:
    """Build Stage 1 placeholder fixed spatted gear wheels & tailwheel (replaced by Stage 2 gear.toml)."""
    wheel_report = {}
    for side, s in (("L", -1.0), ("R", +1.0)):
        wx, wy, wz = 1.660 * s, 0.818, -1.745
        tyre_r = 0.375
        tyre_w = 0.210
        top_piv = Vector((wx, wy, -0.580))
        wh_piv = Vector((wx, wy, wz))

        strut = cylinder_between(f"GearStrut_{side}", (wx, wy, -0.580), (wx, wy, -1.680), 0.048, col_ext)
        tyre = cylinder(f"GearTyreMesh_{side}", (wx, wy, wz), tyre_r, tyre_w, col_ext, vertices=28, axis=(1, 0, 0))
        hub = cylinder(f"GearHubMesh_{side}", (wx, wy, wz), tyre_r * 0.46, tyre_w + 0.008, col_ext, vertices=20, axis=(1, 0, 0))
        apply_material(strut, mats["metal_strut"])
        apply_material(tyre, mats["tyre"])
        apply_material(hub, mats["metal_hub"])
        for o in (strut, tyre, hub):
            ensure_box_uvs(o)

        asm = empty_node(f"GearAssembly{side}", top_piv, col_ext)
        mg = empty_node(f"GearMain{side}", top_piv, col_ext, parent=asm)
        ol = empty_node(f"GearOleo{side}", Vector((wx, wy, -1.350)), col_ext, parent=mg)
        wh = empty_node(f"GearWheel{side}", wh_piv, col_ext, parent=ol)
        th = empty_node(f"GearTyreHub{side}", wh_piv, col_ext, parent=wh)
        repivot_and_parent(strut, top_piv, mg)
        repivot_and_parent(tyre, wh_piv, th)
        repivot_and_parent(hub, wh_piv, th)

        mn_w, mx_w = obj_bbox(tyre)
        wheel_report[f"main_{side}"] = {
            "center_B": [round(v, 4) for v in wh_piv],
            "bottom_z_B": round(mn_w.z, 4),
            "ry": round(0.5 * (mx_w.y - mn_w.y), 4),
            "rz": round(0.5 * (mx_w.z - mn_w.z), 4),
        }

    # Fixed tailwheel
    tw_ctr = Vector((0.0, -6.442, -0.565))
    tw_top = Vector((0.0, -6.370, -0.250))
    tw_r = 0.090
    tw_w = 0.068
    tw_fork = cylinder_between("GearTailFork", (0.0, -6.370, -0.250), (0.0, -6.442, -0.545), 0.022, col_ext)
    tw_tyre = cylinder("GearTailTyreMesh", tuple(tw_ctr), tw_r, tw_w, col_ext, vertices=22, axis=(1, 0, 0))
    tw_hub = cylinder("GearTailHubMesh", tuple(tw_ctr), tw_r * 0.45, tw_w + 0.006, col_ext, vertices=16, axis=(1, 0, 0))
    apply_material(tw_fork, mats["metal_strut"])
    apply_material(tw_tyre, mats["tyre"])
    apply_material(tw_hub, mats["metal_hub"])
    for o in (tw_fork, tw_tyre, tw_hub):
        ensure_box_uvs(o)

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
    return wheel_report


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=DEFAULT_SRC_GLB)
    ap.add_argument("--fast", action="store_true", help="skip 4K Cycles bake & skin synth")
    args = ap.parse_args(argv)
    src_glb = os.path.expanduser(args.src)
    if not os.path.isfile(src_glb):
        raise SystemExit(f"[d3a1] Missing unpacked CC0 donor GLB: {src_glb}")

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    col_ext = bpy.data.collections.new("EXTERIOR")
    col_cock = bpy.data.collections.new("COCKPIT")
    col_tmp = bpy.data.collections.new("_TMP")
    for c in (col_ext, col_cock, col_tmp):
        bpy.context.scene.collection.children.link(c)

    bpy.ops.import_scene.gltf(filepath=src_glb)
    bpy.context.view_layer.update()

    # Strip 100% of donor materials, embedded textures, UVs, color layers, empties & bake datum transform
    r_level = Matrix.Rotation(math.radians(-LEVEL_PITCH_DEG), 4, "X") @ Matrix.Rotation(math.radians(180.0), 4, "Z")
    t_datum = Matrix.Translation((0.0, -Y_COG_SHIFT, -Z_THRUST_RAW)) @ r_level

    raw_meshes: dict[str, bpy.types.Object] = {}
    for o in list(bpy.data.objects):
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)
            continue
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = Matrix.Identity(4)
        o.data.transform(t_datum @ mw)
        o.data.materials.clear()
        for uv in list(o.data.uv_layers):
            o.data.uv_layers.remove(uv)
        for ca in list(o.data.color_attributes):
            o.data.color_attributes.remove(ca)
        o.data.update()
        for c in list(o.users_collection):
            c.objects.unlink(o)
        col_tmp.objects.link(o)
        raw_meshes[o.name] = o
    for m in list(bpy.data.materials):
        bpy.data.materials.remove(m)
    for img in list(bpy.data.images):
        bpy.data.images.remove(img)

    # Normalize exact span (14.360 m) & length (10.200 m) across all donor meshes
    mn_raw = Vector((1e9, 1e9, 1e9))
    mx_raw = Vector((-1e9, -1e9, -1e9))
    for o in raw_meshes.values():
        mn, mx = obj_bbox(o)
        for i in range(3):
            mn_raw[i] = min(mn_raw[i], mn[i])
            mx_raw[i] = max(mx_raw[i], mx[i])
    sx = TARGET_SPAN / max(1e-3, mx_raw.x - mn_raw.x)
    sy = TARGET_LENGTH / max(1e-3, mx_raw.y - mn_raw.y)
    sz = 0.5 * (sx + sy)
    s_mat = Matrix.Diagonal((sx, sy, sz, 1.0))
    for o in raw_meshes.values():
        o.data.transform(s_mat)
        o.data.update()
    print(f"[d3a1] Raw leveled span={mx_raw.x - mn_raw.x:.4f} len={mx_raw.y - mn_raw.y:.4f} -> scale=({sx:.5f}, {sy:.5f}, {sz:.5f})")

    # -----------------------------------------------------------------------
    # 1. Classify `cowl_flaps` (main airframe skin: fuselage, wings, hstab, fin, spats)
    # -----------------------------------------------------------------------
    weld_and_orient(raw_meshes["cowl_flaps"], dist=0.0005, recalc=False)
    cowl_islands = extract_islands(raw_meshes["cowl_flaps"], col_tmp, "air")
    fuse_parts: list[bpy.types.Object] = []
    wing_parts: list[bpy.types.Object] = []
    hstab_parts: list[bpy.types.Object] = []
    fin_parts: list[bpy.types.Object] = []
    spat_parts: list[bpy.types.Object] = []

    for ob, nf, mn, mx in cowl_islands:
        cx, cy, cz = 0.5 * (mn.x + mx.x), 0.5 * (mn.y + mx.y), 0.5 * (mn.z + mx.z)
        sz_b = mx - mn
        if abs(cx) > 1.35 and 0.30 < cy < 1.38 and cz < -0.55 and sz_b.x < 0.55:
            # Fixed wheel spats & trouser leg fairings
            spat_parts.append(ob)
        elif abs(cx) < 0.32 and cy < -3.00 and mx.z > 0.45:
            # Vertical fin, rudder, and rudder trim tab
            fin_parts.append(ob)
        elif cy < -4.20 and sz_b.x > 0.35 and -0.15 < cz < 0.60:
            # Horizontal tailplane, tips, center, elevators
            hstab_parts.append(ob)
        elif (abs(cx) > 0.90 or sz_b.x > 4.0) and -3.00 < cy < 1.35 and cz < 0.55:
            # Center wing, outer wings, donor ailerons, wingtips
            wing_parts.append(ob)
        else:
            # Main fuselage, chin oil cooler scoop, cowl cooling flaps, tailwheel fairing
            fuse_parts.append(ob)

    print(
        f"[d3a1] cowl_flaps classified: fuse={len(fuse_parts)} wing={len(wing_parts)} "
        f"hstab={len(hstab_parts)} fin={len(fin_parts)} spat={len(spat_parts)}"
    )

    fuse_all = join_objects(fuse_parts, "FuseAll", col_tmp)
    wings_raw = join_objects(wing_parts, "WingsRaw", col_tmp)
    hstab_raw = join_objects(hstab_parts, "HStabRaw", col_tmp)
    fin_all = join_objects(fin_parts, "FinAll", col_tmp)
    spats_obj = join_objects(spat_parts, "WheelSpats", col_tmp)
    for label, grp in (("fuse", fuse_all), ("wing", wings_raw), ("hstab", hstab_raw), ("fin", fin_all), ("spats", spats_obj)):
        gmn, gmx = obj_bbox(grp)
        print(f"[d3a1] group {label:5s}: min={tuple(round(v, 3) for v in gmn)} max={tuple(round(v, 3) for v in gmx)} polys={len(grp.data.polygons)}")

    # Decimate & weld each airframe group cleanly to keep Stage 1 LOD0 ~49k tris (headroom for Stage 2 gear <= 58k)
    for o, ratio in ((fuse_all, 0.22), (wings_raw, 0.21), (hstab_raw, 0.28), (fin_all, 0.32), (spats_obj, 0.34)):
        weld_and_orient(o, dist=0.0018, recalc=False)
        decimate(o, ratio)
        weld_and_orient(o, dist=0.0015, recalc=False)
        orient_airframe_outward(o)

    # Open bottom of wheel spats cleanly around the tyre exit (z < -1.89) so Stage 2 wheel has zero mesh clash
    bm_sp = bmesh.new()
    bm_sp.from_mesh(spats_obj.data)
    drop_sp = [
        f for f in bm_sp.faces
        if f.calc_center_median().z < -1.86 and abs(f.calc_center_median().x) > 1.54
        and abs(f.calc_center_median().x) < 1.78 and 0.42 < f.calc_center_median().y < 1.22
        and f.normal.z < -0.55
    ]
    if drop_sp:
        bmesh.ops.delete(bm_sp, geom=drop_sp, context="FACES")
        bmesh.ops.delete(bm_sp, geom=[v for v in bm_sp.verts if not v.link_faces], context="VERTS")
        bm_sp.to_mesh(spats_obj.data)
        spats_obj.data.update()
    bm_sp.free()

    # Create materials (loaded after 4K bake on full run)
    mats = create_common_materials(TEX_DIR, "d3a1", load_airframe=False)
    mats["cockpit_dark"] = make_material("cockpit_ijn_green", (0.14, 0.20, 0.13), metallic=0.10, roughness=0.65)
    mats["hot_steel"] = make_material("exhaust_hot_steel", (0.16, 0.11, 0.08), metallic=0.72, roughness=0.52)
    mats["engine_dark"] = make_material("engine_kinsei_dark", (0.10, 0.10, 0.11), metallic=0.68, roughness=0.45)
    mats["nav_red"] = make_material("nav_red_glass", (0.85, 0.08, 0.06), metallic=0.0, roughness=0.12)
    mats["nav_green"] = make_material("nav_green_glass", (0.06, 0.78, 0.14), metallic=0.0, roughness=0.12)
    mats["nav_white"] = make_material("nav_white_glass", (0.94, 0.92, 0.85), metallic=0.0, roughness=0.12)

    # -----------------------------------------------------------------------
    # 2. Plane-bisect zero-pivot control surfaces (AileronL/R, FlapL/R, ElevatorL/R, Rudder)
    # -----------------------------------------------------------------------
    fin_obj, rudder_obj = bisect_plane_split(
        fin_all,
        Vector((0.0, RUDDER_HINGE_Y, 0.90)),
        Vector((0.0, 1.0, 0.0)),
        "Fin", "Rudder", col_ext,
        cap_pos=True, cap_neg=True,
    )
    rudder_piv = Vector((0.0, RUDDER_HINGE_Y, 0.90))
    rudder_axis = Vector((0.0, 0.0, 1.0))
    rudder_obj.data.transform(Matrix.Translation(-rudder_piv))
    rudder_obj.data.update()
    rudder_obj.location = rudder_piv

    wing_r, wing_l = bisect_plane_split(wings_raw, Vector((0, 0, 0)), Vector((1, 0, 0)), "WingR", "WingL", col_tmp)
    hstab_r, hstab_l = bisect_plane_split(hstab_raw, Vector((0, 0, 0)), Vector((1, 0, 0)), "HStabR", "HStabL", col_tmp)
    wing_l_env = duplicate_mesh(wing_l, "WingL_Env", col_tmp)
    wing_r_env = duplicate_mesh(wing_r, "WingR_Env", col_tmp)
    hstab_l_env = duplicate_mesh(hstab_l, "HStabL_Env", col_tmp)
    hstab_r_env = duplicate_mesh(hstab_r, "HStabR_Env", col_tmp)

    ail_l_yr, ail_l_yt = chord_fraction_hinge([wing_l_env], side=-1, x_root=3.70, x_tip=6.48, fraction=0.74, y_probe=-0.35)
    ail_r_yr, ail_r_yt = chord_fraction_hinge([wing_r_env], side=+1, x_root=3.70, x_tip=6.48, fraction=0.74, y_probe=-0.35)
    flp_l_yr, flp_l_yt = chord_fraction_hinge([wing_l_env], side=-1, x_root=0.82, x_tip=3.48, fraction=0.78, y_probe=-0.35)
    flp_r_yr, flp_r_yt = chord_fraction_hinge([wing_r_env], side=+1, x_root=0.82, x_tip=3.48, fraction=0.78, y_probe=-0.35)
    el_l_yr, el_l_yt = chord_fraction_hinge([hstab_l_env], side=-1, x_root=0.24, x_tip=1.90, fraction=0.60, y_probe=-6.30)
    el_r_yr, el_r_yt = chord_fraction_hinge([hstab_r_env], side=+1, x_root=0.24, x_tip=1.90, fraction=0.60, y_probe=-6.30)

    surf_ail_l = rebuild_trailing_surface(
        "AileronL", -1, 3.70, 6.48, ail_l_yr, ail_l_yt,
        [wing_l], [wing_l_env], col_ext, mats["airframe"],
    )
    surf_ail_r = rebuild_trailing_surface(
        "AileronR", +1, 3.70, 6.48, ail_r_yr, ail_r_yt,
        [wing_r], [wing_r_env], col_ext, mats["airframe"],
    )
    surf_flp_l = rebuild_trailing_surface(
        "FlapL", -1, 0.82, 3.48, flp_l_yr, flp_l_yt,
        [wing_l], [wing_l_env], col_ext, mats["airframe"],
    )
    surf_flp_r = rebuild_trailing_surface(
        "FlapR", +1, 0.82, 3.48, flp_r_yr, flp_r_yt,
        [wing_r], [wing_r_env], col_ext, mats["airframe"],
    )
    surf_el_l = rebuild_trailing_surface(
        "ElevatorL", -1, 0.24, 1.90, el_l_yr, el_l_yt,
        [hstab_l], [hstab_l_env], col_ext, mats["airframe"],
    )
    surf_el_r = rebuild_trailing_surface(
        "ElevatorR", +1, 0.24, 1.90, el_r_yr, el_r_yt,
        [hstab_r], [hstab_r_env], col_ext, mats["airframe"],
    )

    wing_main = join_objects(
        [wing_l, wing_r, surf_ail_l.cove, surf_ail_r.cove, surf_flp_l.cove, surf_flp_r.cove],
        "WingsStatic", col_tmp,
    )
    stab_obj = join_objects([hstab_l, hstab_r, surf_el_l.cove, surf_el_r.cove], "HStabStatic", col_tmp)

    # Split fuselage into FuselageFront / FuselageCenter / FuselageRear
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
    carve_cockpit_opening(f_center)

    # -----------------------------------------------------------------------
    # 3. Classify all `aerial_mast` islands (prop, frames, engine, hardware, stripped junk)
    # -----------------------------------------------------------------------
    weld_and_orient(raw_meshes["aerial_mast"], dist=0.0004, recalc=False)
    mast_islands = extract_islands(raw_meshes["aerial_mast"], col_tmp, "hw")
    spinner_parts: list[bpy.types.Object] = []
    blade_parts: list[bpy.types.Object] = []
    frame_parts: list[bpy.types.Object] = []
    sight_parts: list[bpy.types.Object] = []
    reargun_parts: list[bpy.types.Object] = []
    exhaust_parts: list[bpy.types.Object] = []
    engine_parts: list[bpy.types.Object] = []
    hw_parts: list[bpy.types.Object] = []
    stripped_counts = {"decal": 0, "bomb": 0, "wheel": 0, "divebrake": 0, "cockpit_junk": 0}

    for ob, nf, mn, mx in mast_islands:
        if is_thin_floating_decal(mn, mx, nf):
            bpy.data.objects.remove(ob, do_unlink=True)
            stripped_counts["decal"] += 1
            continue
        if is_static_belly_bomb(mn, mx):
            bpy.data.objects.remove(ob, do_unlink=True)
            stripped_counts["bomb"] += 1
            continue
        if is_donor_wheel_part(mn, mx):
            bpy.data.objects.remove(ob, do_unlink=True)
            stripped_counts["wheel"] += 1
            continue
        if is_donor_dive_brake_panel(mn, mx):
            bpy.data.objects.remove(ob, do_unlink=True)
            stripped_counts["divebrake"] += 1
            continue
        if is_donor_cockpit_junk(mn, mx, nf):
            bpy.data.objects.remove(ob, do_unlink=True)
            stripped_counts["cockpit_junk"] += 1
            continue

        is_p, is_sp = is_propeller_part(mn, mx)
        if is_p:
            (spinner_parts if is_sp else blade_parts).append(ob)
        elif is_exterior_telescopic_sight(mn, mx):
            sight_parts.append(ob)
        elif is_exterior_rear_gun(mn, mx):
            reargun_parts.append(ob)
        elif is_canopy_frame_part(mn, mx):
            frame_parts.append(ob)
        elif is_exhaust_pipe(mn, mx):
            exhaust_parts.append(ob)
        elif 0.5 * (mn.y + mx.y) > 1.55 and abs(0.5 * (mn.x + mx.x)) < 0.65 and 0.5 * (mn.z + mx.z) < 0.54:
            engine_parts.append(ob)
        else:
            hw_parts.append(ob)

    print(
        f"[d3a1] aerial_mast classified: spinner={len(spinner_parts)} blades={len(blade_parts)} "
        f"frames={len(frame_parts)} sight={len(sight_parts)} reargun={len(reargun_parts)} "
        f"exhaust={len(exhaust_parts)} engine={len(engine_parts)} hw={len(hw_parts)} "
        f"stripped={stripped_counts}"
    )

    # Propeller assembly: rescale blades radially to exact 3.10 m diameter (R = 1.550 m)
    spinner_obj = join_objects(spinner_parts, "Spinner", col_ext)
    prop_blades = join_objects(blade_parts, "PropellerBlades", col_ext)
    decimate(prop_blades, 0.25)
    weld_and_orient(spinner_obj, dist=0.001, recalc=True)
    weld_and_orient(prop_blades, dist=0.001, recalc=True)
    sp_mn, sp_mx = obj_bbox(spinner_obj)
    bl_mn, bl_mx = obj_bbox(prop_blades)
    prop_hub = Vector((0.0, 0.5 * (bl_mn.y + bl_mx.y), 0.0))
    cur_r = max(math.hypot(v.co.x, v.co.z) for v in prop_blades.data.vertices)
    blade_scale = PROP_RADIUS_M / max(0.5, cur_r)
    for v in prop_blades.data.vertices:
        v.co.x *= blade_scale
        v.co.z *= blade_scale
    prop_blades.data.update()
    print(f"[d3a1] Propeller hub={tuple(round(v, 4) for v in prop_hub)} spinner_y=[{sp_mn.y:.4f},{sp_mx.y:.4f}] r={cur_r:.4f}->{PROP_RADIUS_M:.4f}")

    # Canopy glass & frames split into Windscreen / Sliding Pilot Hood / Rear Gunner Deck
    can_raw = raw_meshes["canopy_glass"]
    decimate(can_raw, 0.35)
    deduplicate_double_walled_glass(can_raw)
    canopy_ws_glass, can_mid_aft = bisect_plane_split(
        can_raw, Vector((0, CANOPY_WS_BOW_Y, 0.7)), Vector((0, 1, 0)),
        "Canopy", "CanMidAft", col_tmp, cap_pos=False, cap_neg=False,
    )
    for c in list(canopy_ws_glass.users_collection):
        c.objects.unlink(canopy_ws_glass)
    col_ext.objects.link(canopy_ws_glass)
    canopy_hood_glass, canopy_rear_glass = bisect_plane_split(
        can_mid_aft, Vector((0, CANOPY_HOOD_AFT_Y, 0.7)), Vector((0, 1, 0)),
        "CanopyHoodGlass", "RearCanopyGlass", col_ext, cap_pos=False, cap_neg=False,
    )

    frame_all = join_objects(frame_parts, "CanopyFrameAll", col_tmp)
    decimate(frame_all, 0.45)
    weld_and_orient(frame_all, dist=0.001, recalc=True)
    ws_frame_mesh, frame_mid_aft = bisect_plane_split(
        frame_all, Vector((0, CANOPY_WS_BOW_Y, 0.7)), Vector((0, 1, 0)),
        "WindscreenFrame", "FrameMidAft", col_tmp, cap_pos=True, cap_neg=True,
    )
    for c in list(ws_frame_mesh.users_collection):
        c.objects.unlink(ws_frame_mesh)
    col_ext.objects.link(ws_frame_mesh)
    hood_frame_mesh, rear_frame_mesh = bisect_plane_split(
        frame_mid_aft, Vector((0, CANOPY_HOOD_AFT_Y, 0.7)), Vector((0, 1, 0)),
        "CanopyHoodFrame", "RearCanopyFrame", col_ext, cap_pos=True, cap_neg=True,
    )

    # Hardware, Kinsei 44 radial, exhausts, nav lights
    hw_obj = join_objects(hw_parts, "ExteriorHardware", col_ext) if hw_parts else None
    eng_obj = join_objects(engine_parts, "ExteriorEngine", col_ext) if engine_parts else None
    exh_obj = join_objects(exhaust_parts, "ExteriorExhaust", col_ext) if exhaust_parts else None
    sight_obj = join_objects(sight_parts, "CanopyFrameLegacy", col_ext) if sight_parts else None
    reargun_obj = join_objects(reargun_parts, "RearGunStatic", col_ext) if reargun_parts else None

    for o, r in ((hw_obj, 0.50), (eng_obj, 0.35), (exh_obj, 0.55), (sight_obj, 0.55), (reargun_obj, 0.50)):
        if o is not None:
            decimate(o, r)
            weld_and_orient(o, dist=0.001, recalc=True)
            set_smooth_shading(o)

    nav_objs = []
    for raw_n, out_n, mat_k in (
        ("nav_red", "NavLightPort", "nav_red"),
        ("nav_green", "NavLightStbd", "nav_green"),
        ("nav_tail", "NavLightTail", "nav_white"),
    ):
        ob = raw_meshes.get(raw_n)
        if ob is not None:
            ob.name = out_n
            for c in list(ob.users_collection):
                c.objects.unlink(ob)
            col_ext.objects.link(ob)
            nav_objs.append((ob, mat_k))

    # Tag painted surfaces & assemble ExteriorStatic (wings + hstab + fixed wheel spats!)
    set_tag_attribute(wing_main, 1)
    set_tag_attribute(stab_obj, 5)
    set_tag_attribute(spats_obj, 6)
    ext_static = join_objects([wing_main, stab_obj, spats_obj], "ExteriorStatic", col_ext)

    for o, t in (
        (f_front, 0), (f_center, 0), (f_rear, 0),
        (surf_ail_l.obj, 2), (surf_ail_r.obj, 2),
        (surf_el_l.obj, 2), (surf_el_r.obj, 2), (rudder_obj, 2),
        (surf_flp_l.obj, 8), (surf_flp_r.obj, 8),
        (spinner_obj, 3),
        (ws_frame_mesh, 4), (hood_frame_mesh, 4), (rear_frame_mesh, 4),
        (fin_obj, 7),
    ):
        set_tag_attribute(o, t)

    painted = [
        f_front, f_center, f_rear, ext_static, fin_obj,
        surf_ail_l.obj, surf_ail_r.obj, surf_flp_l.obj, surf_flp_r.obj,
        surf_el_l.obj, surf_el_r.obj, rudder_obj,
        spinner_obj, ws_frame_mesh, hood_frame_mesh, rear_frame_mesh,
    ]

    # Build Stage 1 fixed gear placeholder before AO bake so wheels cast soft contact AO on spats
    wheel_report = build_stage1_gear(mats, col_ext)

    # Remove all temporary staging meshes BEFORE Cycles AO bake
    for o in list(col_tmp.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(col_tmp)
    col_tmp = None

    if not args.fast:
        pack_shared_uv_atlas(painted, margin=0.0025)
        bake_buffers_and_ao(painted, CACHE_DIR, TEX_DIR, "d3a1", size=4096, ao_size=1024, ao_samples=24)
        subprocess.check_call(["python3", SKIN_SCRIPT, CACHE_DIR, TEX_DIR])
        mats = create_common_materials(TEX_DIR, "d3a1", load_airframe=True)
        mats["cockpit_dark"] = make_material("cockpit_ijn_green", (0.14, 0.20, 0.13), metallic=0.10, roughness=0.65)
        mats["hot_steel"] = make_material("exhaust_hot_steel", (0.16, 0.11, 0.08), metallic=0.72, roughness=0.52)
        mats["engine_dark"] = make_material("engine_kinsei_dark", (0.10, 0.10, 0.11), metallic=0.68, roughness=0.45)
        mats["nav_red"] = make_material("nav_red_glass", (0.85, 0.08, 0.06), metallic=0.0, roughness=0.12)
        mats["nav_green"] = make_material("nav_green_glass", (0.06, 0.78, 0.14), metallic=0.0, roughness=0.12)
        mats["nav_white"] = make_material("nav_white_glass", (0.94, 0.92, 0.85), metallic=0.0, roughness=0.12)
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
    if hw_obj is not None:
        apply_material(hw_obj, mats["metal_strut"])
        ensure_box_uvs(hw_obj)
    if eng_obj is not None:
        apply_material(eng_obj, mats["engine_dark"])
        ensure_box_uvs(eng_obj)
    if exh_obj is not None:
        apply_material(exh_obj, mats["hot_steel"])
        ensure_box_uvs(exh_obj)
    if sight_obj is not None:
        apply_material(sight_obj, mats["engine_dark"])
        ensure_box_uvs(sight_obj)
    if reargun_obj is not None:
        apply_material(reargun_obj, mats["engine_dark"])
        ensure_box_uvs(reargun_obj)
    for ob, mk in nav_objs:
        apply_material(ob, mats[mk])
        ensure_box_uvs(ob)

    # Assemble contract node hierarchies
    prop_root = empty_node("Propeller", prop_hub, col_ext)
    repivot_and_parent(spinner_obj, prop_hub, prop_root)
    repivot_and_parent(prop_blades, prop_hub, prop_root)

    hood_piv = obj_center(canopy_hood_glass)
    ch_root = empty_node("CanopyHood", hood_piv, col_ext)
    repivot_and_parent(canopy_hood_glass, hood_piv, ch_root)
    repivot_and_parent(hood_frame_mesh, hood_piv, ch_root)

    # Rear gunner exterior hide cap: hides folded-down rear greenhouse & static exterior Type 92 in gunner view
    rear_cap_piv = Vector((0.0, -1.40, 0.65))
    rear_cap = empty_node("ExteriorHideCap_rear", rear_cap_piv, col_ext)
    repivot_and_parent(canopy_rear_glass, rear_cap_piv, rear_cap)
    repivot_and_parent(rear_frame_mesh, rear_cap_piv, rear_cap)
    if reargun_obj is not None:
        repivot_and_parent(reargun_obj, rear_cap_piv, rear_cap)

    # Legacy cockpit placeholder + required contract stubs (hidden when hero 3D cockpit is active)
    ci_root = empty_node("CockpitInterior", (0.0, -0.35, 0.40), col_cock)
    empty_node("CockpitStatic", (0.0, -0.35, 0.40), col_cock, parent=ci_root)
    fb_floor = add_fallback_floor(col_cock, mats, center=(0.0, -0.75, -0.05), size=(0.54, 1.95, 0.03))
    add_needle_stubs(col_cock, mats, origin=(0.0, 0.14, 0.48))
    ci_loc = ci_root.location.copy()
    for stub in (fb_floor, *(bpy.data.objects.get(n) for n in (
        "NeedleAirspeed", "NeedleAltimeter", "NeedleCoolant",
        "NeedleFuel", "NeedleManifold", "NeedleOil", "NeedleRpm",
    ))):
        if stub is not None and stub.parent is None:
            wpos = stub.matrix_world.translation.copy()
            stub.parent = ci_root
            stub.location = wpos - ci_loc
    empty_node("DamageSmokeAnchor", (0.0, 1.80, 0.06), col_ext)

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
    if not args.fast:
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
    print("[d3a1] KINEMATICS=" + json.dumps(kin))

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
    print(f"[d3a1] FINAL BBOX: span={d.x:.4f} m, len={d.y:.4f} m, h={d.z:.4f} m, tris={tris:,}")
    print(f"[d3a1] BBOX min={tuple(round(v, 4) for v in mn_all)} max={tuple(round(v, 4) for v in mx_all)}")


if __name__ == "__main__":
    main()
