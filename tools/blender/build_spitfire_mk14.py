"""Build the photoreal Supermarine Spitfire F Mk XIVe exterior from the CC0 MH434 base mesh.

Reproducible pipeline:
  1. Imports the CC0 1.0 Spitfire LF Mk IXc MH434 base mesh
     (`art/reference-models/spitfire-mk9-mh434-mgg8/source/supermarine-spitfire.glb`),
     strips all third-party materials/textures and MH434/ZD-B 3D decal geometry,
     levels from its 10.95 deg three-point stance into the Iron Skies Blender frame
     (+Y nose, +X starboard, +Z up, origin at CoG/eye), and aligns to the
     authoritative Spitfire F Mk XIVe datum (`11.23 m` span, `9.96 m` length,
     `THRUST_Z = 0.15 m`, `SPINNER_TIP_Y = 4.86 m`) and untouched
     `spitfire-mk14_cockpit.glb` (`build_spitfire_mk14_cockpit.py` compatibility
     exports preserved).
  2. Adapts the airframe into authentic Griffon 65 Spitfire F Mk XIVe configuration:
     - Elongated Griffon 65 nose cowling (`+0.20 m` forward cowl stretch + longer
       `0.72 m` pointed Rotol spinner -> `+0.33 m` nose reach ahead of wing LE)
       with twin upper Griffon V-12 cylinder-head rocker cover bulges, deeper
       lower chin carburettor/oil-cooler intake scoop + core, and recessed 6-stub
       exhaust manifold slots per side (12x flared stubs total).
     - Larger pointed Sky Type S `Spinner` + 5-blade Rotol `Propeller` (`3.18 m`
       diameter, `PROP_RADIUS = 1.59 m`) with RAF Trainer Yellow outer tips.
     - Cut-down rear fuselage spine (`Y in [-3.40, +0.66]`, `SILL_Z = 0.665`) and
       tapered cockpit sill collar aligned strictly around `spitfire-mk14_cockpit.glb`
       with zero interior poke-through, sliced seamlessly into `FuselageFront`,
       `FuselageCenter`, and `FuselageRear`.
     - Enlarged broad high-aspect vertical `Fin` and deep curved Griffon `Rudder`
       with aerodynamic horn balance, trim tab, and tail navigation light.
     - Symmetrical twin deep underwing radiator/intercooler baths (`|X| = 1.15 m`)
       with recessed intake cores and articulated `RadiatorFlapL/R` exit shutters.
     - E-wing armament: 2x outboard 20 mm Hispano Mk II cannon barrels (`|X| = 2.30 m`)
       + 2x upper-wing teardrop cannon breech blisters + 2x inboard .50 cal M2
       flush leading-edge ports (`|X| = 1.83 m`, clearing `R_prop = 1.59 m`).
     - Carved RAF Interior Grey-Green recessed circular wheel wells + leg troughs
       with ribs, retract jacks, and brass hydraulic lines; articulated
       `GearMainL/R`/`GearOleoL/R`/`GearWheelL/R`/`GearDoorsL/R` (`Z_min = -1.500 m`)
       and retractable `GearTail`/`GearWheelTail` (`Z_min = -0.410 m`) matching
       `aircraft.json` gear heights.
     - Split hinged `FlapL/R` (fixed upper trailing-edge skin + Interior Grey-Green
       flap bay), `AileronL/R`, `ElevatorL/R`, clear flat armoured windscreen +
       quarter panes (`Canopy`), framed sliding bubble `CanopyHood`, and exterior
       tub/Gyro Mk II sight (`CanopyFrameLegacy`).
  3. Packs all `airframe` surfaces into a single 4K UV atlas, bakes 2K Cycles AO
     and 4K world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`), and synthesizes
     100% original 4K PBR maps (`spitfire_mk14_paint_albedo.png`,
     `spitfire_mk14_camo_normal.png`, `spitfire_mk14_camo_orm.png`,
     `spitfire_mk14_camo_ao.png`) via `build_spitfire_mk14_skin.py` (Protected ADR-0015).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_spitfire_mk14.py

Fast geometry-only test (skips 4K texture bakes):
    AIRCRAFT_FAST=1 flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_spitfire_mk14.py

Outputs:
    game/assets/aircraft/spitfire-mk14/model/spitfire-mk14_lod0.glb
    art/aircraft/spitfire-mk14/spitfire-mk14.blend
"""

from __future__ import annotations

import math
import os
import shutil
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
    loft,
    material,
    mesh_object,
    naca_offset,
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
import build_spitfire as mh  # noqa: E402


# ---------------------------------------------------------------------------
# Authoritative Mk XIVe dimensions & compatibility exports (cockpit untouched)
# ---------------------------------------------------------------------------

ID = "spitfire-mk14"
SPAN = 11.23
SPAN_HALF = SPAN / 2.0
LENGTH = 9.96

SPINNER_TIP_Y = 4.86
THRUST_Z = 0.15
BP = Blueprint("spitfire-mk14", nose_y=SPINNER_TIP_Y, thrust_z=THRUST_Z)


def _y(s: float) -> float:
    """Model Y of a station measured aft of the spinner tip."""
    return SPINNER_TIP_Y - s


SPINNER_BACK_S = 0.95
WINDSCREEN_S = 3.96
HOOD_FRONT_S = 4.32
HOOD_REAR_S = 5.45
REAR_PANEL_END_S = 5.65
FAIRING_END_S = 5.80
SILL_Z = THRUST_Z + 0.315  # 0.465 (matches lowered Mk XIVe sill: ~215 mm below eye)

CANOPY_TOP = BP.top_curve(
    windows=[(_y(WINDSCREEN_S - 0.02), _y(9.9))],
    anchors=[(_y(WINDSCREEN_S), 0.645),
             (_y(HOOD_FRONT_S), 0.858),
             (_y(4.55), 0.880),
             (_y(4.78), 0.863),
             (_y(5.02), 0.802),
             (_y(5.26), 0.672),
             (_y(HOOD_REAR_S), 0.565),
             (_y(HOOD_REAR_S + 0.08), 0.555)],
    radius=1,
)


def canopy_ring(y, width, top, base=0.450, count=21, exponent=2.4):
    """Half-superellipse canopy section imported by build_spitfire_mk14_cockpit.py."""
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


def canopy_base_z(y: float) -> float:
    """Lower glazing sill Z along windscreen/hood (rises cleanly onto forward cowl ahead of bow)."""
    s = BP.s(y)
    if s >= HOOD_FRONT_S:
        return SILL_Z - 0.015
    f = max(0.0, min(1.0, (HOOD_FRONT_S - s) / (HOOD_FRONT_S - WINDSCREEN_S)))
    return (SILL_Z - 0.015) + 0.110 * (f ** 1.3)


def canopy_profile(y: float) -> tuple[float, float]:
    """(half width, top z) of the XIVe clear-view hood imported by build_spitfire_mk14_cockpit.py."""
    s = BP.s(y)
    top = CANOPY_TOP(y)
    if s < HOOD_FRONT_S:
        f = max(0.0, min(1.0, (s - WINDSCREEN_S) / (HOOD_FRONT_S - WINDSCREEN_S)))
        width = 0.215 + 0.135 * math.sin(0.5 * math.pi * f)
    else:
        f = max(0.0, min(1.0, (s - HOOD_FRONT_S) / (HOOD_REAR_S - HOOD_FRONT_S)))
        width = 0.350 + 0.022 * math.sin(math.pi * min(1.0, f)) - 0.115 * max(0.0, f - 0.68) / 0.32
    return width, top


# Alignment shift from MH434 Mk IX frame (NOSE_Y=4.28, THRUST_Z=0.23) to Mk XIVe frame:
# aligns windscreen foot (0.755 + 0.255 = 1.010) to untouched spitfire-mk14_cockpit.glb,
# and shifts thrust line from 0.23 down to 0.15 m.
BASE_DY = 0.255
BASE_DZ = -0.080

# Static oleo squat tuned so main tyre bottom sits at Z = -1.500 m (aircraft.json: 1.50)
# and tail tyre bottom sits at Z = -0.410 m (aircraft.json: 0.41).
MAIN_GEAR_STATIC_SQUAT_M = 0.260
TAIL_GEAR_STATIC_SQUAT_M = 0.140

# Fuselage cutaway slice planes enclosing spitfire-mk14_cockpit.glb (Y in [-0.690, +1.018]).
FUSELAGE_CUT_FRONT_Y = 1.15
FUSELAGE_CUT_REAR_Y = -0.85

PROP_Y = 4.38
PROP_RADIUS = 1.59


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def empty(name: str, location, collection: bpy.types.Collection) -> bpy.types.Object:
    obj = bpy.data.objects.new(name, None)
    collection.objects.link(obj)
    obj.empty_display_type = "PLAIN_AXES"
    obj.empty_display_size = 0.18
    obj.location = location
    return obj


def parent_keep(child: bpy.types.Object, parent: bpy.types.Object) -> None:
    bpy.context.view_layer.update()
    child.parent = parent
    child.matrix_parent_inverse = parent.matrix_world.inverted()


def repivot_and_parent(obj: bpy.types.Object, pivot: Vector, parent: bpy.types.Object) -> None:
    bpy.context.view_layer.update()
    obj.data.transform(Matrix.Translation(-pivot) @ obj.matrix_world)
    obj.matrix_world = Matrix.Translation(pivot)
    parent_keep(obj, parent)


def set_part_tag(obj: bpy.types.Object, tag_id: int) -> None:
    attr = obj.data.color_attributes.get("part_tag")
    if attr is None:
        attr = obj.data.color_attributes.new(name="part_tag", type="FLOAT_COLOR", domain="CORNER")
    val = tag_id / 10.0
    attr.data.foreach_set("color", [val, 1.0, 0.0, 1.0] * len(attr.data))


def shift_islands(islands: list[dict], dx: float = 0.0, dy: float = BASE_DY, dz: float = BASE_DZ) -> list[dict]:
    d = Vector((dx, dy, dz))
    out = []
    for isl in islands:
        coords = [p + d for p in isl["coords"]]
        lo = Vector((min(p.x for p in coords), min(p.y for p in coords), min(p.z for p in coords)))
        hi = Vector((max(p.x for p in coords), max(p.y for p in coords), max(p.z for p in coords)))
        out.append({
            "coords": coords,
            "faces": isl["faces"],
            "min": lo,
            "max": hi,
            "size": hi - lo,
            "ctr": (lo + hi) * 0.5,
            "n_faces": isl["n_faces"],
            "rgb": isl["rgb"],
        })
    return out


def make_bvh(objs: list[bpy.types.Object]) -> BVHTree:
    verts: list[Vector] = []
    tris: list[tuple[int, int, int]] = []
    for obj in objs:
        obj.data.calc_loop_triangles()
        off = len(verts)
        mw = obj.matrix_world
        verts.extend(mw @ v.co for v in obj.data.vertices)
        tris.extend((t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off) for t in obj.data.loop_triangles)
    return BVHTree.FromPolygons(verts, tris, all_triangles=True)


def smoothstep_scalar(e0: float, e1: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - e0) / max(e1 - e0, 1e-6)))
    return t * t * (3.0 - 2.0 * t)


def tapered_tube(name, p0, p1, r0, r1, collection, mat, segments=14):
    a = Vector(p0)
    b = Vector(p1)
    axis = b - a
    length = axis.length
    direction = axis / max(length, 1e-6)
    ref = Vector((0.0, 0.0, 1.0)) if abs(direction.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    u = direction.cross(ref).normalized()
    v = direction.cross(u).normalized()
    rings = []
    for t, radius in ((0.0, r0), (0.55, (r0 + r1) * 0.5), (1.0, r1)):
        center = a + axis * t
        ring = [
            tuple(center + (u * math.cos(math.tau * i / segments) + v * math.sin(math.tau * i / segments)) * radius)
            for i in range(segments)
        ]
        rings.append(ring)
    return loft(name, rings, collection, mat, cap_start=True, cap_end=True, split_angle_deg=42.0)


def rounded_rect_ring(y: float, cx: float, cz: float, half_w: float, half_h: float, corner: float, count: int = 8):
    corner = min(corner, half_w * 0.9, half_h * 0.9)
    hw = half_w - corner
    hh = half_h - corner
    corners = [
        (cx + hw, cz + hh, 0.0),
        (cx - hw, cz + hh, 0.5 * math.pi),
        (cx - hw, cz - hh, math.pi),
        (cx + hw, cz - hh, 1.5 * math.pi),
    ]
    ring = []
    per = max(2, count // 4 + 1)
    for cx0, cz0, start in corners:
        for i in range(per):
            a = start + (0.5 * math.pi) * i / (per - 1)
            ring.append((cx0 + corner * math.cos(a), y, cz0 + corner * math.sin(a)))
    return ring


def _wing_surface_z(bvh: BVHTree, x: float, y: float) -> tuple[float, float]:
    h_lo, _, _, _ = bvh.ray_cast(Vector((x, y, -2.0)), Vector((0.0, 0.0, 1.0)), 4.0)
    h_hi, _, _, _ = bvh.ray_cast(Vector((x, y, 2.0)), Vector((0.0, 0.0, -1.0)), 4.0)
    return (h_lo.z if h_lo is not None else -0.38, h_hi.z if h_hi is not None else -0.08)


# ---------------------------------------------------------------------------
# Materials
# ---------------------------------------------------------------------------


def create_materials(texture_dir: str) -> dict[str, bpy.types.Material]:
    paint_path = os.path.join(texture_dir, "spitfire_mk14_paint_albedo.png")
    normal_path = os.path.join(texture_dir, "spitfire_mk14_camo_normal.png")
    orm_path = os.path.join(texture_dir, "spitfire_mk14_camo_orm.png")

    for path, rgba in (
        (paint_path, [0.35, 0.38, 0.36, 1.0]),
        (normal_path, [0.5, 0.5, 1.0, 1.0]),
        (orm_path, [1.0, 0.52, 0.03, 1.0]),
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
        "rad_core": material("rad_core", (0.042, 0.040, 0.036), roughness=0.72, metallic=0.45),
        "glass": material("glass", (0.62, 0.74, 0.74), roughness=0.06, metallic=0.04, alpha=0.15, double_sided=True),
        "port_lens": material("port_lens", (0.42, 0.014, 0.010), roughness=0.12, metallic=0.15),
        "starboard_lens": material("starboard_lens", (0.012, 0.28, 0.095), roughness=0.12, metallic=0.15),
        "tail_lens": material("tail_lens", (0.85, 0.84, 0.78), roughness=0.12, metallic=0.10),
        "interior": material("interior", (0.085, 0.11, 0.072), roughness=0.74, metallic=0.06),
        "cockpit_dark": material("cockpit_dark", (0.018, 0.019, 0.018), roughness=0.78, metallic=0.08),
        "leather": material("leather", (0.075, 0.032, 0.018), roughness=0.66, metallic=0.02),
        "harness": material("harness", (0.22, 0.19, 0.11), roughness=0.90, metallic=0.0),
        "pilot_suit": material("pilot_suit", (0.082, 0.095, 0.115), roughness=0.86, metallic=0.0),
        "pilot_mae_west": material("pilot_mae_west", (0.58, 0.44, 0.12), roughness=0.76, metallic=0.0),
        "pilot_skin": material("pilot_skin", (0.42, 0.27, 0.20), roughness=0.62, metallic=0.0),
        "pilot_scarf": material("pilot_scarf", (0.68, 0.66, 0.58), roughness=0.72, metallic=0.0),
        "gauge_face": material("gauge_face", (0.45, 0.44, 0.40), roughness=0.55, metallic=0.05),
        "needle": material("needle", (0.82, 0.82, 0.76), roughness=0.45, metallic=0.10),
    }


# ---------------------------------------------------------------------------
# Fuselage sculpting: Griffon nose stretch, cut-down XIVe spine & cockpit collar
# ---------------------------------------------------------------------------


def build_and_slice_mk14_fuselage(
    fuse_isls: list[dict],
    door_isls: list[dict],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[bpy.types.Object, bpy.types.Object, bpy.types.Object]:
    """Adapt MH434 fuselage to Griffon 65 Mk XIVe proportions around spitfire-mk14_cockpit.glb."""
    raw = mh.make_mesh_from_islands(
        "FuselageRaw",
        fuse_isls,
        exterior,
        mats["airframe"],
        decimate_ratio=0.25,
        split_angle_deg=180.0,
    )

    bm = bmesh.new()
    bm.from_mesh(raw.data)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    # 1. Remove MH434 internal cockpit tray / bulkhead faces & open the XIVe cockpit bay
    #    over Y in [-0.62, +0.91] matching lowered SILL_Z = 0.465 and shifted cockpit interior.
    def sill_cut_half_w(yq: float) -> float:
        if yq > 0.54:
            t = max(0.0, min(1.0, (yq - 0.54) / (0.91 - 0.54)))
            return 0.335 + (0.200 - 0.335) * t
        if yq < 0.0:
            t = max(0.0, min(1.0, (yq + 0.62) / 0.62))
            return 0.240 + (0.345 - 0.240) * t
        return 0.345

    drop_faces = []
    for f in bm.faces:
        c = f.calc_center_median()
        if -0.60 <= c.y <= 0.92 and abs(c.x) < sill_cut_half_w(c.y) and c.z > 0.38:
            drop_faces.append(f)
        elif -0.62 <= c.y <= 0.90 and abs(c.x) < 0.31 and -0.18 <= c.z <= 0.52:
            drop_faces.append(f)
        # Drop any flat front nose cap so spinner backplate transition is hollow/clean
        elif c.y > 3.94 and f.normal.y > 0.72:
            drop_faces.append(f)
    if drop_faces:
        bmesh.ops.delete(bm, geom=drop_faces, context="FACES")

    # 2. Deform vertices into authentic Griffon 65 + XIVe cut-down fuselage geometry:
    #    - Stretch forward Griffon 65 engine cowling (+0.20 m ahead of Y=2.25 -> nose ring 4.16 m)
    #    - Circularise very front nose ring around THRUST_Z=0.15, R=0.325 m to mate spinner
    #    - Lower MH434's high-back dorsal spine aft of Y=0.54 down to XIVe cut-down turtledeck
    #    - Keep MH434's sleek curved elliptical cockpit flanks (no artificial boxy side bulge!)
    #    - Extend aft tailcone slightly to Y = -4.50 to meet enlarged Griffon fin/rudder post
    for v in bm.verts:
        p = v.co
        # (a) Griffon 65 forward cowling stretch & sleek lower nose upward tuck
        #     (FM 30-30 & CF-GMZ: smooth upward-swept lower Griffon cowling ahead of y=2.85,
        #      removing MH434's deeper Merlin-66 lower chin overhang.)
        if p.y > 2.25:
            t_f = smoothstep_scalar(2.25, 3.88, p.y)
            p.y += 0.200 * t_f
            # Sleek Griffon lower nose taper below thrust line (y in [2.65, 4.16])
            if p.y > 2.65 and p.z < THRUST_Z:
                # Piecewise-linear target lower belly matching FM 30-30 & CF-GMZ
                nose_pts = (
                    (2.65, -0.585), (2.85, -0.535), (3.00, -0.485),
                    (3.30, -0.435), (3.60, -0.355), (4.00, -0.215), (4.16, -0.175),
                )
                # Raw MH434 shifted lower belly envelope at the same stretched y
                raw_pts = (
                    (2.65, -0.590), (2.85, -0.580), (3.00, -0.573),
                    (3.30, -0.552), (3.60, -0.498), (4.00, -0.295), (4.16, -0.175),
                )
                def _interp_y(pts, yq):
                    if yq <= pts[0][0]:
                        return pts[0][1]
                    if yq >= pts[-1][0]:
                        return pts[-1][1]
                    for (y0, z0), (y1, z1) in zip(pts, pts[1:]):
                        if y0 <= yq <= y1:
                            return z0 + (z1 - z0) * (yq - y0) / (y1 - y0)
                    return pts[-1][1]
                z_tgt = _interp_y(nose_pts, p.y)
                z_raw = _interp_y(raw_pts, p.y)
                if z_tgt > z_raw + 1e-4:
                    scale_z = (THRUST_Z - z_tgt) / max(THRUST_Z - z_raw, 0.10)
                    wy_n = smoothstep_scalar(2.65, 2.95, p.y) * (1.0 - smoothstep_scalar(4.02, 4.16, p.y))
                    p.z = THRUST_Z + (p.z - THRUST_Z) * (1.0 - wy_n + wy_n * scale_z)
            t_ring = smoothstep_scalar(3.85, 4.16, p.y)
            if t_ring > 0.0:
                dx = p.x
                dz = p.z - THRUST_Z
                r = math.hypot(dx, dz)
                if r > 0.08:
                    target_r = 0.325
                    new_r = r * (1.0 - 0.85 * t_ring) + target_r * (0.85 * t_ring)
                    p.x = dx / r * new_r
                    p.z = THRUST_Z + dz / r * new_r

        # (b) Cut-down rear dorsal spine (Y in [-3.40, 0.58]) meeting rear of bubble hood (Z~0.56)
        if -3.40 <= p.y <= 0.58 and p.z > 0.24:
            if p.y >= -0.59:
                z_crest = 0.565
            else:
                t_sp = max(0.0, min(1.0, (-0.59 - p.y) / (3.25 - 0.59)))
                z_crest = 0.565 - 0.095 * t_sp
            if p.z > z_crest - 0.14:
                wy_d = (
                    smoothstep_scalar(-3.40, -2.95, p.y)
                    * (1.0 - smoothstep_scalar(0.35, 0.58, p.y))
                )
                wz_d = smoothstep_scalar(0.24, 0.48, p.z)
                x_norm = min(1.0, abs(p.x) / 0.34)
                z_target = z_crest - 0.13 * (x_norm ** 2.1)
                if p.z > z_target:
                    p.z = p.z * (1.0 - wy_d * wz_d) + z_target * (wy_d * wz_d)

        # (c) Gently keep flanks >= 0.355 m half-width in cockpit mid-section (-0.45..+0.54) at sill Z
        #     without flattening the natural elliptical tumblehome.
        if -0.60 <= p.y <= 0.62 and 0.18 <= p.z <= 0.52 and abs(p.x) > 0.22:
            wy = smoothstep_scalar(-0.60, -0.35, p.y) * (1.0 - smoothstep_scalar(0.45, 0.62, p.y))
            wz = smoothstep_scalar(0.18, 0.34, p.z) * (1.0 - smoothstep_scalar(0.46, 0.54, p.z))
            sx = 1.0 if p.x >= 0.0 else -1.0
            min_w = 0.362 if p.y >= 0.0 else 0.362 - 0.030 * (-p.y / 0.60)
            if abs(p.x) < min_w:
                p.x = sx * (abs(p.x) + (min_w - abs(p.x)) * wy * wz)

        # (d) Extend aft tailcone slightly to Y = -4.50 to meet enlarged fin/rudder hinge
        #     and softly lift the extreme lower sternpost belly so it blends cleanly into Fin/Rudder
        #     instead of forming an abrupt squared step below the tailplane.
        if p.y < -3.00:
            t_aft = smoothstep_scalar(-3.00, -4.34, p.y)
            p.y -= 0.160 * t_aft
        if p.y < -4.05 and p.z < 0.04:
            t_st = smoothstep_scalar(-4.05, -4.48, p.y)
            z_floor = -0.145 + 0.085 * t_st  # -0.145 -> -0.060 smoothly
            if p.z < z_floor:
                p.z = p.z * (1.0 - 0.85 * t_st) + z_floor * (0.85 * t_st)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(raw.data)
    bm.free()
    raw.data.update()

    # 3. Cleanly bisect cockpit cutout at Y=-0.62 / Y=0.91 and Z=0.425, then remove upper raw
    #    walls in the cutout so SillSkirt forms a crisp curved rim up to SILL_Z=0.465.
    bm2 = bmesh.new()
    bm2.from_mesh(raw.data)
    for y_p in (-0.62, 0.0, 0.54, 0.91):
        c_geom = [f for f in bm2.faces if abs(f.calc_center_median().y - y_p) < 0.32 and f.calc_center_median().z > 0.32]
        if c_geom:
            sv = list({v for f in c_geom for v in f.verts})
            se = list({e for f in c_geom for e in f.edges})
            bmesh.ops.bisect_plane(bm2, geom=sv + se + c_geom, plane_co=(0.0, y_p, 0.0), plane_no=(0.0, 1.0, 0.0))
    bm2.faces.ensure_lookup_table()
    z_geom = [f for f in bm2.faces if -0.68 <= f.calc_center_median().y <= 0.94 and f.calc_center_median().z > 0.30]
    if z_geom:
        sv = list({v for f in z_geom for v in f.verts})
        se = list({e for f in z_geom for e in f.edges})
        bmesh.ops.bisect_plane(bm2, geom=sv + se + z_geom, plane_co=(0.0, 0.0, 0.425), plane_no=(0.0, 0.0, 1.0))
    bm2.faces.ensure_lookup_table()
    drop2 = [
        f for f in bm2.faces
        if -0.62 <= f.calc_center_median().y <= 0.91
        and f.calc_center_median().z > 0.425
    ]
    if drop2:
        bmesh.ops.delete(bm2, geom=drop2, context="FACES")
    bmesh.ops.recalc_face_normals(bm2, faces=bm2.faces)
    bm2.to_mesh(raw.data)
    bm2.free()
    raw.data.update()

    bvh_fus = make_bvh([raw])

    def flank_xz(side_s: float, y_q: float) -> tuple[float, float]:
        for z_probe in (0.423, 0.412, 0.398, 0.382, 0.366, 0.348):
            hit_in, _, _, _ = bvh_fus.ray_cast(Vector((side_s * 0.65, y_q, z_probe)), Vector((-side_s, 0.0, 0.0)), 0.50)
            if hit_in is not None and hit_in.x * side_s > 0.25:
                return hit_in.x, z_probe
        cw = sill_cut_half_w(y_q)
        return side_s * (cw + 0.04), 0.405

    skirt_parts: list[bpy.types.Object] = []
    # Slim flush sill collar bridging raw Z=0.425 cut edge to lowered SILL_Z=0.465 (or rising cowl ahead of bow).
    for side in (-1.0, 1.0):
        pts_in, pts_mid, pts_out = [], [], []
        for k in range(21):
            yk = -0.62 + (0.91 - (-0.62)) * k / 20.0
            wk, _ = canopy_profile(min(max(yk, -0.59), 0.90))
            if yk < -0.59:
                t_r = (-0.59 - yk) / 0.03
                wk = wk * (1.0 - 0.05 * t_r)
            z_lip = SILL_Z if yk <= 0.54 else SILL_Z + 0.095 * (((yk - 0.54) / 0.36) ** 1.3)
            x_fl, z_fl = flank_xz(side, min(max(yk, -0.61), 0.89))
            x_outer = abs(x_fl)
            z_outer = z_fl - 0.001
            x_sill = max(0.145, wk - 0.010)
            x_sh = max(x_sill + 0.012, min(x_outer, wk + 0.008))
            pts_in.append((side * x_sill, yk, z_lip - 0.014))
            pts_mid.append((side * x_sh, yk, z_lip - 0.016))
            pts_out.append((side * x_outer, yk, z_outer))
        sv = pts_in + pts_mid + pts_out
        nk = len(pts_in)
        sf = []
        for k in range(nk - 1):
            q1 = (k, nk + k, nk + k + 1, k + 1)
            q2 = (nk + k, 2 * nk + k, 2 * nk + k + 1, nk + k + 1)
            sf.append(q1 if side > 0 else q1[::-1])
            sf.append(q2 if side > 0 else q2[::-1])
        sk_obj = mesh_object(f"SillSkirt_{side:+.0f}", sv, sf, exterior, mats["airframe"],
                             smooth=True, split_angle_deg=30.0)
        bpy.context.view_layer.objects.active = sk_obj
        bpy.ops.object.modifier_apply(modifier="EdgeSplit")
        skirt_parts.append(sk_obj)

    # Rear spine turtledeck cap strictly behind cockpit sill (Y in [-0.715, -0.575]) sealing CanopyHoodGlass rear
    rear_rings = []
    for k in range(5):
        t_r = k / 4.0
        yk = -0.575 - 0.140 * t_r
        xl, zl = flank_xz(-1.0, max(yk, -0.61))
        xr, zr = flank_xz(1.0, max(yk, -0.61))
        crest_z = 0.562 - 0.012 * t_r
        ring = []
        for j in range(13):
            u = -1.0 + 2.0 * j / 12.0
            x_j = xl + (xr - xl) * (j / 12.0)
            z_edge = (zl if u < 0 else zr) - 0.002
            z_nom = z_edge + (crest_z - z_edge) * ((1.0 - u * u) ** 0.72)
            top_hit, _, _, _ = bvh_fus.ray_cast(Vector((x_j, yk, 1.2)), Vector((0.0, 0.0, -1.0)), 1.0)
            if top_hit is not None and top_hit.z > 0.44:
                z_nom = min(z_nom, top_hit.z - 0.002)
            ring.append((x_j, yk, z_nom))
        rear_rings.append(ring)
    r_verts = [v for r in rear_rings for v in r]
    r_faces = [
        (i * 13 + j, (i + 1) * 13 + j, (i + 1) * 13 + j + 1, i * 13 + j + 1)
        for i in range(len(rear_rings) - 1)
        for j in range(12)
    ]
    rb_obj = mesh_object("RearDeckBridge", r_verts, r_faces, exterior, mats["airframe"],
                         smooth=True, split_angle_deg=45.0)
    bpy.context.view_layer.objects.active = rb_obj
    bpy.ops.object.modifier_apply(modifier="EdgeSplit")
    skirt_parts.append(rb_obj)

    # Forward windscreen coaming deck bridge (Y in [0.855, 1.040]) sealing the y=0.91 shoulder cut
    front_rings = []
    for k in range(5):
        yk = 0.855 + (1.040 - 0.855) * (k / 4.0)
        xl, zl = flank_xz(-1.0, yk)
        xr, zr = flank_xz(1.0, yk)
        ring = []
        for j in range(11):
            u = -1.0 + 2.0 * j / 10.0
            x_j = xl + (xr - xl) * (j / 10.0)
            z_edge = (zl if u < 0 else zr) - 0.002
            z_nom = z_edge + (0.630 - z_edge) * ((1.0 - u * u) ** 0.75)
            top_hit, _, _, _ = bvh_fus.ray_cast(Vector((x_j, yk, 1.2)), Vector((0.0, 0.0, -1.0)), 1.0)
            if top_hit is not None and top_hit.z > 0.44:
                z_nom = min(z_nom, top_hit.z - 0.002)
            ring.append((x_j, yk, z_nom))
        front_rings.append(ring)
    f_verts = [v for r in front_rings for v in r]
    f_faces = [
        (i * 11 + j, i * 11 + j + 1, (i + 1) * 11 + j + 1, (i + 1) * 11 + j)
        for i in range(len(front_rings) - 1)
        for j in range(10)
    ]
    cb_obj = mesh_object("CowlDeckBridge", f_verts, f_faces, exterior, mats["airframe"],
                         smooth=True, split_angle_deg=45.0)
    bpy.context.view_layer.objects.active = cb_obj
    bpy.ops.object.modifier_apply(modifier="EdgeSplit")
    skirt_parts.append(cb_obj)

    # 4. Twin upper Griffon 65 V-12 cylinder-head rocker cover bulges (1 per side on upper cowl)
    #    Sleek longitudinal blisters over Y in [2.56, 4.04] fairing into the upper cowl shoulders.
    bvh_cowl = make_bvh([raw])
    for side, sfx in ((-1.0, "L"), (1.0, "R")):
        blister_rings = []
        y0, y1 = 2.56, 4.04
        n_y = 14
        n_c = 14
        for i in range(n_y):
            t = i / (n_y - 1)
            yb = y0 + (y1 - y0) * t
            env = math.sin(math.pi * t) ** 0.65
            # Centerline along upper cowl shoulder (angled slightly inward toward spinner)
            cx = side * (0.295 - 0.045 * t)
            cz_base = 0.415 - 0.065 * t
            # Snap base onto cowl via BVH raycast from upper-outboard diagonal
            ray_o = Vector((cx + side * 0.25, yb, cz_base + 0.35))
            ray_d = Vector((-side * 0.55, 0.0, -0.83)).normalized()
            hit, _, _, _ = bvh_cowl.ray_cast(ray_o, ray_d, 0.9)
            if hit is not None:
                cx = hit.x - side * 0.025
                cz_base = hit.z - 0.025
            rx = 0.078 * env + 0.008
            rz = 0.088 * env + 0.008
            ring = []
            for j in range(n_c):
                a = math.tau * j / n_c
                ring.append((cx + rx * math.cos(a), yb, cz_base + rz * math.sin(a)))
            blister_rings.append(ring)
        bl_obj = loft(f"GriffonRockerBlister_{sfx}", blister_rings, exterior, mats["airframe"],
                      cap_start=True, cap_end=True, split_angle_deg=45.0)
        skirt_parts.append(bl_obj)

    # 5. Tucked Griffon 65 wing-root carburettor intake scoop (Y in [1.85, 2.86])
    #    Matches FM 30-30 & CF-GMZ: sleek lower nose ahead of y=2.86, compact scoop tucked at wing root
    #    reaching z ~ -0.665 m at y = 2.40 and tapering cleanly aft into the wing belly.
    chin_rings = []
    chin_front, chin_back = 2.86, 1.85
    for t, rx, rz, z_off in (
        (0.00, 0.060, 0.020, 0.018),
        (0.20, 0.130, 0.055, 0.012),
        (0.55, 0.165, 0.078, 0.006),
        (0.84, 0.155, 0.062, 0.005),
        (0.97, 0.142, 0.056, 0.005),
        (1.00, 0.130, 0.050, 0.005),  # rolled nose lip
        (0.98, 0.116, 0.044, 0.005),  # inner lip return
        (0.88, 0.110, 0.040, 0.005),  # recessed throat backplate (Y ~ 2.74)
    ):
        yc = chin_back + (chin_front - chin_back) * t
        hit, _, _, _ = bvh_cowl.ray_cast(Vector((0.0, yc, -1.5)), Vector((0.0, 0.0, 1.0)), 2.0)
        z_skin = hit.z if hit is not None else -0.58
        cz = z_skin + z_off
        ring = []
        for j in range(16):
            a = math.pi + math.pi * j / 15.0
            ring.append((rx * math.cos(a), yc, cz + rz * math.sin(a)))
        chin_rings.append(ring)
    skirt_parts.append(loft("GriffonChinIntake", chin_rings, exterior, mats["airframe"],
                            cap_start=True, cap_end=True, split_angle_deg=36.0))

    # Clear stale MH434 custom split normals before joining crisp EdgeSplit parts
    bpy.context.view_layer.objects.active = raw
    if raw.data.has_custom_normals:
        bpy.ops.mesh.customdata_custom_splitnormals_clear()
    raw = join_meshes("FuselageIntact", [raw] + skirt_parts, exterior)
    set_part_tag(raw, 0)

    # 6. Slice seamlessly into FuselageFront / FuselageCenter / FuselageRear
    def _cut_piece(name: str, keep_fn) -> bpy.types.Object:
        copy = raw.copy()
        copy.data = raw.data.copy()
        copy.name = name
        exterior.objects.link(copy)

        bm_c = bmesh.new()
        bm_c.from_mesh(copy.data)
        for cut_y in (FUSELAGE_CUT_FRONT_Y, FUSELAGE_CUT_REAR_Y):
            bmesh.ops.bisect_plane(
                bm_c,
                geom=bm_c.verts[:] + bm_c.edges[:] + bm_c.faces[:],
                plane_co=(0.0, cut_y, 0.0),
                plane_no=(0.0, 1.0, 0.0),
            )
        drop = [f for f in bm_c.faces if not keep_fn(f.calc_center_median().y)]
        if drop:
            bmesh.ops.delete(bm_c, geom=drop, context="FACES")
        bm_c.to_mesh(copy.data)
        bm_c.free()
        copy.data.update()

        # Restrict normal transfer strictly to vertices near the Y cut seams so crisp
        # EdgeSplit corners on SillSkirt / GriffonChinIntake stay untouched.
        seam_vg = copy.vertex_groups.new(name="CutSeam")
        seam_idx = [
            v.index for v in copy.data.vertices
            if abs(v.co.y - FUSELAGE_CUT_FRONT_Y) < 0.22 or abs(v.co.y - FUSELAGE_CUT_REAR_Y) < 0.22
        ]
        if seam_idx:
            seam_vg.add(seam_idx, 1.0, "REPLACE")
            dt = copy.modifiers.new("FuseNormals", "DATA_TRANSFER")
            dt.object = raw
            dt.vertex_group = seam_vg.name
            dt.use_loop_data = True
            dt.data_types_loops = {"CUSTOM_NORMAL"}
            dt.loop_mapping = "NEAREST_POLYNOR"
            bpy.context.view_layer.objects.active = copy
            bpy.ops.object.modifier_apply(modifier=dt.name)
            if (vg := copy.vertex_groups.get("CutSeam")) is not None:
                copy.vertex_groups.remove(vg)
        set_part_tag(copy, 0)
        return copy

    f_front = _cut_piece("FuselageFront", lambda y: y >= FUSELAGE_CUT_FRONT_Y)
    f_center = _cut_piece("FuselageCenter", lambda y: FUSELAGE_CUT_REAR_Y <= y <= FUSELAGE_CUT_FRONT_Y)
    f_rear = _cut_piece("FuselageRear", lambda y: y <= FUSELAGE_CUT_REAR_Y)
    bpy.data.objects.remove(raw, do_unlink=True)

    if door_isls:
        door_obj = mh.make_mesh_from_islands(
            "CockpitDoorPanel",
            door_isls,
            exterior,
            mats["airframe"],
            decimate_ratio=1.0,
            split_angle_deg=45.0,
        )
        # Shift slightly outward (+1.5 cm X) so it sits flush on flared cockpit flank
        for v in door_obj.data.vertices:
            v.co.x -= 0.015
        set_part_tag(door_obj, 0)
        f_center = join_meshes("FuselageCenter", [f_center, door_obj], exterior)

    return f_front, f_center, f_rear


# ---------------------------------------------------------------------------
# Enlarged Broad Griffon Vertical Fin & Curved Horn-Balanced Rudder
# ---------------------------------------------------------------------------


def build_griffon_fin_and_rudder(
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[bpy.types.Object, bpy.types.Object]:
    """Build enlarged Spitfire F Mk XIV broad vertical fin and curved Griffon rudder."""
    hinge_y = -4.48
    root_z = -0.02
    top_z = 1.62  # FM 30-30 & CF-GMZ broad Griffon XIV crown (+1.620 m)

    # Profile stations: (z, leading_edge_y, trailing_edge_y)
    # Measured from FM 30-30 sheet 199 & SDASM CF-GMZ: broad dorsal entry at Y = -3.18 rising
    # to the broad XIV crown at Z = 1.620 (Y = -4.45), with curved horn-balanced rudder sweeping
    # cleanly down through (-4.65, 1.545), (-4.85, 1.345), (-5.00, 1.030) to (-5.07, 0.72).
    profile = [
        (-0.07, -4.36, -4.64),
        (0.02, -4.24, -4.82),
        (0.20, -4.05, -4.96),
        (0.42, -3.72, -5.06),
        (0.56, -3.18, -5.09),  # dorsal fin fillet entry on cut-down spine
        (0.72, -3.44, -5.08),
        (0.85, -3.60, -5.06),
        (1.00, -3.74, -5.015),
        (1.18, -3.89, -4.93),
        (1.34, -4.01, -4.835),
        (1.44, -4.10, -4.765),  # aerodynamic horn balance transition
        (1.53, -4.21, -4.670),
        (1.59, -4.32, -4.575),
        (1.62, -4.42, -4.495),
    ]

    fin_rings = []
    rudder_rings = []
    hinge_z = 0.80
    for z, le_y, te_y in profile:
        chord = max(0.08, le_y - te_y)
        # Above Z=1.38 the rudder horn balance sweeps ahead of the vertical hinge post
        local_hinge_y = hinge_y if z < 1.38 else (hinge_y + (le_y - hinge_y) * min(0.65, (z - 1.38) / 0.24))
        hinge_frac = max(0.18, min(0.82, (le_y - local_hinge_y) / chord))
        thickness = 0.105 - 0.040 * max(0.0, min(1.0, (z - 0.45) / (top_z - 0.45)))

        def half(c: float) -> float:
            return naca_offset(0.0, 0.4, thickness, c)[1]

        def pt(c: float, sign: float) -> tuple[float, float, float]:
            return (sign * half(c) * chord, le_y - c * chord, z)

        fin_cs = [hinge_frac * 0.5 * (1.0 - math.cos(math.pi * i / 12.0)) for i in range(13)]
        rud_cs = [hinge_frac + (1.0 - hinge_frac) * i / 9.0 for i in range(10)]

        fin_rings.append([pt(c, 1.0) for c in fin_cs] + [pt(c, -1.0) for c in reversed(fin_cs[1:])])
        rudder_rings.append([
            (p[0], p[1] - hinge_y, p[2] - hinge_z)
            for p in ([pt(c, 1.0) for c in rud_cs] + [pt(c, -1.0) for c in reversed(rud_cs[:-1])])
        ])

    fin_obj = loft("Fin", fin_rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=34.0)
    set_part_tag(fin_obj, 7)

    rud_pivot = Vector((0.0, hinge_y, hinge_z))
    rud_empty = empty("Rudder", rud_pivot, exterior)
    rud_surf = loft("RudderSurface", rudder_rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=34.0)
    rud_surf.location = rud_pivot
    set_part_tag(rud_surf, 2)

    # Flush rudder trim tab + tail navigation light lens on trailing edge
    trim_tab = box("RudderTrimTab", (0.0, -5.04, 0.58), (0.016, 0.10, 0.34), exterior, mats["airframe"])
    set_part_tag(trim_tab, 2)
    rud_body = join_meshes("RudderBody", [rud_surf, trim_tab], exterior)
    repivot_and_parent(rud_body, rud_pivot, rud_empty)

    tail_nav = cylinder("NavLightTail", (0.0, -5.095, 0.42), 0.016, 0.028, exterior, mats["tail_lens"],
                        axis=(0.0, 1.0, 0.0), vertices=10)
    repivot_and_parent(tail_nav, rud_pivot, rud_empty)

    return fin_obj, rud_empty


# ---------------------------------------------------------------------------
# Symmetrical Twin Deep Underwing Radiators, E-Wing Armament & Nose Hardware
# ---------------------------------------------------------------------------


def build_mk14_radiators_and_details(
    wing_obj: bpy.types.Object,
    f_front: bpy.types.Object,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[list[bpy.types.Object], list[bpy.types.Object]]:
    """Build symmetrical Mk XIV twin deep radiators, E-wing cannons/blisters, 12x exhausts & aerials."""
    af_parts: list[bpy.types.Object] = []
    hw_parts: list[bpy.types.Object] = []
    bvh_w = make_bvh([wing_obj])
    bvh_ff = make_bvh([f_front])

    # 1. Symmetrical Twin Deep Underwing Radiator & Intercooler Baths (|X| = 1.15 m, Y in [-0.15, +1.36])
    #    Rolled aerodynamic front intake lip curving inward into a 14 cm recessed throat (watertight).
    bath_x = 1.15
    intake_y = 1.36
    outlet_y = -0.15
    rad_profile = [
        # (y_offset_frac, depth below wing skin, half width, corner radius)
        # Inner front recessed throat -> rolled intake lip -> outer aerodynamic fairing -> rolled exit
        (0.10, 0.130, 0.212, 0.032),   # recessed throat backplate (inner front)
        (0.02, 0.138, 0.222, 0.036),   # inner intake lip wall
        (-0.012, 0.150, 0.236, 0.042), # rounded leading intake lip
        (0.00, 0.162, 0.250, 0.046),   # outer intake mouth
        (0.12, 0.255, 0.295, 0.065),
        (0.38, 0.285, 0.305, 0.070),
        (0.68, 0.265, 0.295, 0.065),
        (0.90, 0.215, 0.265, 0.050),
        (1.00, 0.165, 0.240, 0.040),   # outer trailing exit lip
        (0.95, 0.135, 0.210, 0.032),   # recessed exit duct wall
    ]
    for side, sfx in ((-1.0, "L"), (1.0, "R")):
        cx = side * bath_x
        rings = []
        for f, depth, hw, corner in rad_profile:
            y = intake_y + (outlet_y - intake_y) * f
            zlo, _ = _wing_surface_z(bvh_w, cx, min(intake_y, max(outlet_y, y)))
            skin = zlo + 0.025
            rings.append(rounded_rect_ring(y, cx, skin - 0.5 * depth, hw, 0.5 * depth + 0.015, corner))
        rad_housing = loft(f"RadiatorBath_{sfx}", rings, exterior, mats["airframe"],
                           cap_start=True, cap_end=True, split_angle_deg=32.0)
        set_part_tag(rad_housing, 1)
        af_parts.append(rad_housing)

        # Dark recessed intake throat & honeycomb radiator core tucked deep inside the rolled lip
        zlo_in, _ = _wing_surface_z(bvh_w, cx, intake_y - 0.08)
        hw_parts.append(box(f"RadIntakeMask_{sfx}", (cx, intake_y - 0.11, zlo_in - 0.078),
                            (0.415, 0.03, 0.132), exterior, mats["exhaust_bore"]))
        hw_parts.append(box(f"RadCore_{sfx}", (cx, intake_y - 0.085, zlo_in - 0.078),
                            (0.405, 0.025, 0.125), exterior, mats["rad_core"]))
        zlo_out, _ = _wing_surface_z(bvh_w, cx, outlet_y + 0.04)
        hw_parts.append(box(f"RadExitBaffle_{sfx}", (cx, outlet_y + 0.055, zlo_out - 0.078),
                            (0.40, 0.03, 0.132), exterior, mats["rad_core"]))

        # Articulated thermostatic radiator exit flap (contract node RadiatorFlapL/R)
        flap_pivot = Vector((cx, outlet_y + 0.08, zlo_out - 0.16))
        rad_flap = box(f"RadiatorFlap{sfx}", (cx, outlet_y - 0.03, zlo_out - 0.175),
                       (0.42, 0.22, 0.016), exterior, mats["airframe"], rotation=(math.radians(10.0), 0.0, 0.0))
        set_part_tag(rad_flap, 1)
        # Keep pivot at forward lip so runtime rotation works cleanly
        bpy.context.view_layer.update()
        rad_flap.data.transform(Matrix.Translation(-flap_pivot) @ rad_flap.matrix_world)
        rad_flap.matrix_world = Matrix.Translation(flap_pivot)

    # 2. Tucked wing-root carburettor intake dark mouth & internal honeycomb core
    chin_y_mouth = 2.790
    chin_y_core = 2.765
    hit_ch, _, _, _ = bvh_ff.ray_cast(Vector((0.0, chin_y_mouth, -1.50)), Vector((0.0, 0.0, 1.0)), 1.5)
    z_chin_bot = hit_ch.z if hit_ch is not None else -0.62
    z_chin_mid = z_chin_bot + 0.042
    hw_parts.append(loft("ChinIntakeMouth", [
        [(0.102 * math.cos(a), chin_y_mouth - 0.010, z_chin_mid + 0.032 * math.sin(a))
         for a in (math.tau * i / 18 for i in range(18))],
        [(0.102 * math.cos(a), chin_y_mouth + 0.008, z_chin_mid + 0.032 * math.sin(a))
         for a in (math.tau * i / 18 for i in range(18))],
    ], exterior, mats["exhaust_bore"], cap_start=True, cap_end=True, split_angle_deg=45.0))
    hw_parts.append(loft("ChinIntakeCore", [
        [(0.098 * math.cos(a), chin_y_core - 0.010, z_chin_mid + 0.029 * math.sin(a))
         for a in (math.tau * i / 18 for i in range(18))],
        [(0.098 * math.cos(a), chin_y_core + 0.010, z_chin_mid + 0.029 * math.sin(a))
         for a in (math.tau * i / 18 for i in range(18))],
    ], exterior, mats["rad_core"], cap_start=True, cap_end=True, split_angle_deg=45.0))

    # 3. BVH-flush curved 6-stub Griffon exhaust manifold slots & 12x stubs hugging tapered cowl flanks
    def cowl_flank_x(side_s: float, yq: float, zq: float) -> float:
        hit, _, _, _ = bvh_ff.ray_cast(Vector((side_s * 0.90, yq, zq)), Vector((-side_s, 0.0, 0.0)), 0.85)
        if hit is not None and hit.x * side_s > 0.15:
            return hit.x
        return side_s * (0.362 - 0.020 * max(0.0, min(1.0, (yq - 2.65) / 1.20)))

    for side, sfx in ((-1.0, "L"), (1.0, "R")):
        # Curved dark manifold backing plate contoured to local cowl skin (flush +3 mm out / -22 mm in)
        slot_rings = []
        n_slot = 14
        y_s0, y_s1 = 2.64, 3.86
        z_lo_s, z_hi_s = 0.224, 0.304
        for k in range(n_slot):
            ys = y_s0 + (y_s1 - y_s0) * k / (n_slot - 1)
            x_lo = cowl_flank_x(side, ys, z_lo_s)
            x_hi = cowl_flank_x(side, ys, z_hi_s)
            x_in_lo = x_lo - side * 0.022
            x_in_hi = x_hi - side * 0.022
            x_out_lo = x_lo + side * 0.004
            x_out_hi = x_hi + side * 0.004
            ring = [
                (x_in_lo, ys, z_lo_s),
                (x_out_lo, ys, z_lo_s),
                (x_out_hi, ys, z_hi_s),
                (x_in_hi, ys, z_hi_s),
            ]
            slot_rings.append(ring if side > 0 else list(reversed(ring)))
        hw_parts.append(loft(f"ExhaustSlot_{sfx}", slot_rings, exterior, mats["exhaust_bore"],
                             cap_start=True, cap_end=True, split_angle_deg=35.0))
        for i in range(6):
            sy = 3.78 - i * 0.21
            sz = 0.265
            x_sk = cowl_flank_x(side, sy, sz)
            base = (x_sk - side * 0.018, sy, sz)
            tip = (x_sk + side * 0.072, sy - 0.135, sz - 0.015)
            hw_parts.append(tapered_tube(f"ExhaustStub_{sfx}_{i}", base, tip, 0.025, 0.036,
                                         exterior, mats["hot_steel"], segments=12))
            hw_parts.append(cylinder(f"ExhaustBore_{sfx}_{i}", tip, 0.023, 0.020, exterior, mats["exhaust_bore"],
                                     axis=(side * 0.42, -0.88, -0.10), vertices=10))

    # 4. E-Wing Armament:
    #    - 2x outboard 20 mm Hispano Mk II cannon barrels at |X| = 2.30 m (muzzle Y ~ 2.66 m)
    #    - 2x upper-wing teardrop cannon breech blisters at |X| = 2.30 m
    #    - 2x inboard .50 cal Browning M2 flush ports at |X| = 1.83 m (clearing R_prop = 1.59 m)
    for side, sfx in ((-1.0, "L"), (1.0, "R")):
        # Outboard 20 mm Hispano
        cx = side * 2.30
        le_y = 2.364
        _, z_up = _wing_surface_z(bvh_w, cx, 2.00)
        zlo_le, zhi_le = _wing_surface_z(bvh_w, cx, le_y - 0.08)
        zc = 0.5 * (zlo_le + zhi_le)
        # Conical root fairing + protruding barrel + dark hollow muzzle
        hw_parts.append(tapered_tube(f"CannonShroud_{sfx}", (cx, le_y - 0.06, zc), (cx, le_y + 0.12, zc),
                                     0.042, 0.024, exterior, mats["airframe"] if False else mats["gun_metal"], segments=12))
        hw_parts.append(tapered_tube(f"CannonBarrel_{sfx}", (cx, le_y + 0.08, zc), (cx, le_y + 0.30, zc),
                                     0.022, 0.018, exterior, mats["gun_metal"], segments=12))
        hw_parts.append(cylinder(f"CannonMuzzle_{sfx}", (cx, le_y + 0.302, zc), 0.011, 0.012,
                                 exterior, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=10))

        # Characteristic E-wing upper-wing teardrop cannon breech blister over |X| = 2.30 m
        bl_rings = []
        by0, by1 = 1.48, 2.12
        for k in range(11):
            t = k / 10.0
            yb = by0 + (by1 - by0) * t
            _, z_w = _wing_surface_z(bvh_w, cx, yb)
            env = math.sin(math.pi * t) ** 0.72
            hw_b = 0.115 * env + 0.008
            hh_b = 0.072 * env + 0.005
            ring = []
            for j in range(14):
                a = math.pi * j / 13.0
                ring.append((cx + hw_b * math.cos(a), yb, z_w - 0.012 + hh_b * math.sin(a)))
            bl_rings.append(ring)
        bl_obj = loft(f"EWingCannonBlister_{sfx}", bl_rings, exterior, mats["airframe"],
                      cap_start=True, cap_end=True, split_angle_deg=42.0)
        set_part_tag(bl_obj, 1)
        af_parts.append(bl_obj)

        # Inboard .50 cal M2 flush wing leading-edge port at |X| = 1.83 m (outboard of R_prop = 1.59 m)
        ix = side * 1.83
        hits_i = []
        for z_i in range(-40, 10, 2):
            h, _, _, _ = bvh_w.ray_cast(Vector((ix, 3.5, z_i / 100.0)), Vector((0.0, -1.0, 0.0)), 3.0)
            if h is not None:
                hits_i.append(h)
        if hits_i:
            le_i = max(hits_i, key=lambda p: p.y)
            ile_y = le_i.y
            izc = le_i.z
        else:
            ile_y = 2.384
            zlo_i, zhi_i = _wing_surface_z(bvh_w, ix, ile_y - 0.08)
            izc = 0.5 * (zlo_i + zhi_i)
        hw_parts.append(cylinder(f"MgPortRing_{sfx}", (ix, ile_y + 0.004, izc), 0.028, 0.016,
                                 exterior, mats["gun_metal"], axis=(0.0, 1.0, 0.0), vertices=12))
        hw_parts.append(cylinder(f"MgPortBore_{sfx}", (ix, ile_y + 0.008, izc), 0.016, 0.014,
                                 exterior, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=10))

    # 5. Dorsal whip aerial mast on cut-down spine (Y = -1.65)
    hw_parts.append(tapered_tube("AntennaMast", (0.0, -1.58, 0.62), (0.0, -1.72, 0.96),
                                 0.016, 0.004, exterior, mats["dark"], segments=8))

    return af_parts, hw_parts


# ---------------------------------------------------------------------------
# Larger Pointed Griffon Spinner & 5-Blade Rotol Propeller (3.18 m diameter)
# ---------------------------------------------------------------------------


def build_griffon_propeller_and_spinner(
    prop_blade_isls: list[dict],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[bpy.types.Object, bpy.types.Object, list[bpy.types.Object]]:
    """Build pointed Griffon Rotol spinner (Y=4.14..4.86) and 5-blade 3.18 m Rotol propeller."""
    # 1. Pointed Griffon Rotol Spinner (part_tag = 3, Sky Type S)
    #    Base radius 0.325 m at Y=4.145 tapering smoothly to tip at SPINNER_TIP_Y=4.860
    sp_rings = []
    y_back = 4.145
    y_tip = SPINNER_TIP_Y
    n_r = 14
    n_c = 32
    for i in range(n_r):
        f = i / (n_r - 1)
        y = y_back + (y_tip - y_back) * f
        # Sleek ogive taper to pointed nose tip
        rad = max(0.005, 0.325 * ((1.0 - f) ** 0.72)) if i < n_r - 1 else 0.005
        sp_rings.append([
            (rad * math.cos(math.tau * k / n_c), y, THRUST_Z + rad * math.sin(math.tau * k / n_c))
            for k in range(n_c)
        ])
    spinner_obj = loft("Spinner", sp_rings, exterior, mats["airframe"],
                       cap_start=True, cap_end=True, split_angle_deg=48.0)
    set_part_tag(spinner_obj, 3)

    # Dark recessed gap collar between spinner backplate and cowl nose ring
    collar = cylinder("SpinnerCollar", (0.0, y_back + 0.006, THRUST_Z), 0.322, 0.024,
                      exterior, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=32)

    # 2. 5-Blade Rotol Propeller (`Propeller` empty at (0, PROP_Y=4.38, THRUST_Z=0.15))
    prop_pivot = Vector((0.0, PROP_Y, THRUST_Z))
    prop_empty = empty("Propeller", prop_pivot, exterior)

    # Pick one clean vertical (+Z) blade island from MH434 and normalize it for 5-way cloning
    blade_src = max(
        prop_blade_isls,
        key=lambda isl: isl["ctr"].z - THRUST_Z - abs(isl["ctr"].x),
    )
    src_pts = blade_src["coords"]
    src_y_mid = sum(p.y for p in src_pts) / len(src_pts)
    src_r_max = max(math.hypot(p.x, p.z - THRUST_Z) for p in src_pts)
    r_scale = PROP_RADIUS / max(src_r_max, 0.8)

    # Center source blade in X/Y and align radial axis along +Z around (0, 0, 0)
    src_cx = sum(p.x for p in src_pts if p.z > THRUST_Z + 0.4) / max(
        1, sum(1 for p in src_pts if p.z > THRUST_Z + 0.4)
    )
    local_verts = [
        Vector((p.x - src_cx, p.y - src_y_mid, (p.z - THRUST_Z) * r_scale))
        for p in src_pts
    ]

    blade_objs = []
    tip_objs = []
    for k in range(5):
        ang = math.tau * k / 5.0
        rot_m = Matrix.Rotation(ang, 4, "Y")
        v_k = [prop_pivot + (rot_m @ v) for v in local_verts]

        b_mesh = bpy.data.meshes.new(f"PropBladeBody_{k}")
        b_mesh.from_pydata(v_k, [], blade_src["faces"])
        b_mesh.update()
        b_obj = bpy.data.objects.new(f"PropBladeBody_{k}", b_mesh)
        exterior.objects.link(b_obj)
        b_obj.data.materials.append(mats["prop_blade"])
        for poly in b_obj.data.polygons:
            poly.use_smooth = True

        bpy.ops.object.select_all(action="DESELECT")
        b_obj.select_set(True)
        bpy.context.view_layer.objects.active = b_obj
        dec = b_obj.modifiers.new("Decimate", "DECIMATE")
        dec.ratio = 0.18
        bpy.ops.object.modifier_apply(modifier=dec.name)
        es = b_obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        es.use_edge_angle = True
        es.split_angle = math.radians(38.0)
        bpy.ops.object.modifier_apply(modifier=es.name)

        # Split outer 10 cm yellow warning tip
        t_obj = b_obj.copy()
        t_obj.data = b_obj.data.copy()
        t_obj.name = f"PropBladeTip_{k}"
        exterior.objects.link(t_obj)
        t_obj.data.materials.clear()
        t_obj.data.materials.append(mats["tip_yellow"])

        for part, keep_tip in ((b_obj, False), (t_obj, True)):
            bm_b = bmesh.new()
            bm_b.from_mesh(part.data)
            drop = [
                f for f in bm_b.faces
                if (math.hypot(f.calc_center_median().x - prop_pivot.x,
                               f.calc_center_median().z - prop_pivot.z) >= 1.485) != keep_tip
            ]
            if drop:
                bmesh.ops.delete(bm_b, geom=drop, context="FACES")
            bm_b.to_mesh(part.data)
            bm_b.free()
            part.data.update()

        blade_objs.append(b_obj)
        tip_objs.append(t_obj)

    blades = join_meshes("PropellerBlades", blade_objs, exterior)
    repivot_and_parent(blades, prop_pivot, prop_empty)
    tips = join_meshes("PropellerBladeTips", tip_objs, exterior)
    repivot_and_parent(tips, prop_pivot, prop_empty)
    prop_root = cylinder("PropellerRoot", prop_pivot, 0.17, 0.22, exterior, mats["dark"],
                         axis=(0.0, 1.0, 0.0), vertices=20)
    repivot_and_parent(prop_root, prop_pivot, prop_empty)

    return spinner_obj, prop_empty, [collar]


# ---------------------------------------------------------------------------
# Clear Armoured Windscreen & Framed Bubble Canopy aligned to spitfire-mk14_cockpit.glb
# ---------------------------------------------------------------------------


def build_mk14_canopy(
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> None:
    """Build flat armoured windscreen + clear-view bubble canopy aligned to spitfire-mk14_cockpit.glb."""
    count = 41
    front_y = _y(WINDSCREEN_S)   # +1.010
    bow_y = _y(HOOD_FRONT_S)     # +0.660
    rear_y = _y(HOOD_REAR_S)     # -0.490

    def _section(y: float) -> list[tuple[float, float, float]]:
        w, top = canopy_profile(y)
        return canopy_ring(y, w, top, base=canopy_base_z(y), count=count)

    front_ring = _section(front_y)
    bow_ring = _section(bow_y)

    def _near_x(ring, x_target):
        return min(ring, key=lambda p: abs(p[0] - x_target))

    fl = _near_x(front_ring, -0.145)
    fr = _near_x(front_ring, +0.145)
    bl = _near_x(bow_ring, -0.110)
    br = _near_x(bow_ring, +0.110)

    wind_verts = [fl, fr, br, bl]
    wind_faces = [(0, 1, 2, 3)]

    for s in (-1.0, 1.0):
        top_pt = Vector(br if s > 0 else bl)
        foot_pt = Vector(fr if s > 0 else fl)
        ribs = []
        for k in range(13):
            t = k / 12.0
            y_k = foot_pt.y + (top_pt.y - foot_pt.y) * t
            ring_k = _section(y_k)
            arm_edge = foot_pt.lerp(top_pt, t)
            side = ring_k if s > 0 else list(reversed(ring_k))
            boundary = min(
                range(len(side) // 2 + 1),
                key=lambda idx: (Vector(side[idx]) - arm_edge).length_squared,
            )
            side_path = [Vector(pt) for pt in side[:boundary + 1]]
            row = []
            for j in range(13):
                target = j / 12.0 * (len(side_path) - 1)
                lo_i = int(target)
                hi_i = min(lo_i + 1, len(side_path) - 1)
                row.append(side_path[lo_i].lerp(side_path[hi_i], target - lo_i))
            ribs.append(row)
        base_idx = len(wind_verts)
        nr, nc = len(ribs), len(ribs[0])
        for row in ribs:
            wind_verts.extend(row)
        for i in range(nr - 1):
            for j in range(nc - 1):
                q = (base_idx + i * nc + j, base_idx + i * nc + j + 1,
                     base_idx + (i + 1) * nc + j + 1, base_idx + (i + 1) * nc + j)
                wind_faces.append(q if s > 0 else q[::-1])

    canopy_obj = mesh_object("Canopy", wind_verts, wind_faces, exterior, mats["glass"],
                             smooth=True, split_angle_deg=45.0)

    # Windscreen framing (parented to Canopy so cockpit view hides both cleanly)
    wf_parts = []
    wf_corners = [fl, fr, br, bl]
    for i in range(4):
        wf_parts.append(cylinder_between(f"WindArmourFrame_{i}", wf_corners[i], wf_corners[(i + 1) % 4],
                                         0.013, exterior, mats["airframe"], vertices=10))
    for s in (-1.0, 1.0):
        foot_pt = fr if s > 0 else fl
        sill_bow = bow_ring[0] if s > 0 else bow_ring[-1]
        sill_front = front_ring[0] if s > 0 else front_ring[-1]
        sh_pt = br if s > 0 else bl
        wf_parts.append(cylinder_between(f"WindQuarterSill_{s:+.0f}", sill_front, sill_bow,
                                         0.014, exterior, mats["airframe"], vertices=10))
        wf_parts.append(cylinder_between(f"WindQuarterFoot_{s:+.0f}", sill_front, foot_pt,
                                         0.013, exterior, mats["airframe"], vertices=10))
        wf_parts.append(cylinder_between(f"WindQuarterArch_{s:+.0f}", sill_bow, sh_pt,
                                         0.013, exterior, mats["airframe"], vertices=10))
    # Rear-view mirror blister on windscreen crown (tracks lowered CANOPY_TOP)
    wf_parts.append(box("WindscreenMirror", (0.0, bow_y + 0.025, 0.858), (0.105, 0.052, 0.042),
                        exterior, mats["airframe"], rotation=(math.radians(-10.0), 0.0, 0.0)))
    wind_frame = join_meshes("WindscreenFrame", wf_parts, exterior)
    set_part_tag(wind_frame, 4)
    repivot_and_parent(wind_frame, Vector((0.0, 0.0, 0.0)), canopy_obj)

    # Sliding clear-view bubble CanopyHood (parented under Canopy so cockpit view hides both)
    hood_pivot = Vector((0.0, bow_y, SILL_Z))
    canopy_hood = empty("CanopyHood", hood_pivot, exterior)
    parent_keep(canopy_hood, canopy_obj)

    ys_hood = [rear_y + (bow_y - rear_y) * i / 16.0 for i in range(17)]
    hood_rings = [_section(y) for y in ys_hood]
    hood_verts = [v for r in hood_rings for v in r] + [(0.0, rear_y, SILL_Z - 0.015)]
    rear_hub_idx = len(hood_verts) - 1
    hood_faces = [
        (i * count + j, i * count + j + 1, (i + 1) * count + j + 1, (i + 1) * count + j)
        for i in range(len(hood_rings) - 1)
        for j in range(count - 1)
    ] + [
        (rear_hub_idx, j + 1, j) for j in range(count - 1)
    ]
    hood_glass = mesh_object("CanopyHoodGlass", hood_verts, hood_faces, exterior, mats["glass"],
                             smooth=True, split_angle_deg=55.0)
    repivot_and_parent(hood_glass, hood_pivot, canopy_hood)

    hf_parts = [
        tube_from_points("HoodFrontBow", _section(bow_y)[::2], 0.012, exterior, mats["airframe"], resolution=0),
        tube_from_points("HoodRearBow", _section(rear_y)[::2], 0.012, exterior, mats["airframe"], resolution=0),
    ]
    for s in (-1.0, 1.0):
        idx = 0 if s > 0 else -1
        pts = [r[idx] for r in hood_rings]
        hf_parts.append(tube_from_points(f"HoodSlideRail_{s:+.0f}", pts, 0.013, exterior, mats["airframe"], resolution=0))
    hood_frame = join_meshes("CanopyHoodFrame", hf_parts, exterior)
    set_part_tag(hood_frame, 4)
    repivot_and_parent(hood_frame, hood_pivot, canopy_hood)


def build_exterior_cockpit_legacy(mats: dict[str, bpy.types.Material], exterior: bpy.types.Collection) -> bpy.types.Object:
    """Exterior cockpit tub, seat, Gyro Mk II sight, panel & seated 1944 RAF pilot visible through bubble hood."""
    dy, dz = 0.255, -0.075
    parts = [
        box("ExtCockpitFloor", (0.0, -0.02 + dy, -0.08 + dz), (0.62, 1.18, 0.04), exterior, mats["interior"]),
        box("ExtCockpitWallL", (-0.33, -0.02 + dy, 0.24 + dz), (0.04, 1.18, 0.46), exterior, mats["interior"]),
        box("ExtCockpitWallR", (0.33, -0.02 + dy, 0.24 + dz), (0.04, 1.18, 0.46), exterior, mats["interior"]),
        box("ExtCockpitRear", (0.0, -0.60 + dy, 0.24 + dz), (0.62, 0.05, 0.46), exterior, mats["interior"]),
        box("ExtCockpitFront", (0.0, 0.58 + dy, 0.24 + dz), (0.62, 0.05, 0.46), exterior, mats["interior"]),
        box("ExtCoamingFront", (0.0, 0.56 + dy, 0.56 + dz), (0.54, 0.14, 0.06), exterior, mats["cockpit_dark"],
            rotation=(math.radians(-10.0), 0.0, 0.0)),
        box("ExtCoamingL", (-0.32, -0.02 + dy, 0.49 + dz), (0.042, 1.14, 0.04), exterior, mats["leather"]),
        box("ExtCoamingR", (0.32, -0.02 + dy, 0.49 + dz), (0.042, 1.14, 0.04), exterior, mats["leather"]),
        box("ExtPanel", (0.0, 0.54 + dy, 0.43 + dz), (0.48, 0.04, 0.34), exterior, mats["cockpit_dark"],
            rotation=(math.radians(-8.0), 0.0, 0.0)),
        box("ExtSeatPan", (0.0, -0.32 + dy, 0.04 + dz), (0.36, 0.32, 0.06), exterior, mats["interior"]),
        box("ExtSeatBack", (0.0, -0.49 + dy, 0.25 + dz), (0.36, 0.05, 0.36), exterior, mats["interior"],
            rotation=(math.radians(9.0), 0.0, 0.0)),
        box("ExtSeatArmour", (0.0, -0.55 + dy, 0.33 + dz), (0.38, 0.032, 0.44), exterior, mats["cockpit_dark"]),
        box("ExtHeadPad", (0.0, -0.51 + dy, 0.61 + dz), (0.16, 0.07, 0.10), exterior, mats["leather"]),
        box("ExtGyroBase", (0.0, 0.48 + dy, 0.61 + dz), (0.12, 0.13, 0.09), exterior, mats["cockpit_dark"]),
        box("ExtGyroGlass", (0.0, 0.43 + dy, 0.69 + dz), (0.11, 0.008, 0.09), exterior, mats["glass"],
            rotation=(math.radians(32.0), 0.0, 0.0)),
        cylinder_between("ExtStick", (0.0, 0.25 + dy, -0.03 + dz), (0.0, 0.21 + dy, 0.29 + dz), 0.020, exterior, mats["cockpit_dark"], vertices=10),
    ]
    for side in (-1.0, 1.0):
        parts.append(box(f"ExtHarness_{side:+.0f}", (side * 0.10, -0.43 + dy, 0.31 + dz), (0.040, 0.022, 0.34),
                         exterior, mats["harness"], rotation=(math.radians(10.0), 0.0, 0.0)))

    # Seated 1944 RAF Spitfire Mk XIVe Pilot Figure (helmet top Z=0.790 well inside bubble hood Z~0.885)
    py_off = 0.135
    pz_off = -0.028
    parts.append(tube_from_points("PilotTorso", [
        (0.0, -0.22 + py_off, 0.08 + pz_off),
        (0.0, -0.24 + py_off, 0.29 + pz_off),
        (0.0, -0.25 + py_off, 0.49 + pz_off),
    ], 0.140, exterior, mats["pilot_suit"], resolution=1))
    parts.append(box("PilotShoulders", (0.0, -0.25 + py_off, 0.47 + pz_off), (0.34, 0.15, 0.105), exterior, mats["pilot_suit"]))
    parts.append(box("PilotMaeWestCollar", (0.0, -0.23 + py_off, 0.53 + pz_off), (0.21, 0.15, 0.055), exterior, mats["pilot_mae_west"]))
    for s in (-1.0, 1.0):
        parts.append(box(f"PilotMaeWestLobe_{s:+.0f}", (s * 0.078, -0.15 + py_off, 0.35 + pz_off),
                         (0.098, 0.080, 0.22), exterior, mats["pilot_mae_west"], rotation=(math.radians(-6.0), 0.0, 0.0)))
        parts.append(box(f"PilotHarness_{s:+.0f}", (s * 0.084, -0.13 + py_off, 0.35 + pz_off),
                         (0.032, 0.022, 0.30), exterior, mats["harness"], rotation=(math.radians(-6.0), 0.0, 0.0)))
        parts.append(cylinder_between(f"PilotThigh_{s:+.0f}", (s * 0.095, -0.18 + py_off, 0.09 + pz_off),
                                      (s * 0.105, 0.12 + py_off, 0.07 + pz_off), 0.060, exterior, mats["pilot_suit"], vertices=10))
        parts.append(cylinder_between(f"PilotShin_{s:+.0f}", (s * 0.105, 0.12 + py_off, 0.07 + pz_off),
                                      (s * 0.105, 0.36 + py_off, -0.02 + pz_off), 0.046, exterior, mats["pilot_suit"], vertices=10))
    parts.append(cylinder_between("PilotArmR_Upper", (0.16, -0.23 + py_off, 0.46 + pz_off),
                                  (0.14, -0.01 + py_off, 0.29 + pz_off), 0.042, exterior, mats["pilot_suit"], vertices=10))
    parts.append(cylinder_between("PilotArmR_Fore", (0.14, -0.01 + py_off, 0.29 + pz_off),
                                  (0.02, 0.21 + dy, 0.26 + dz), 0.035, exterior, mats["pilot_suit"], vertices=10))
    parts.append(cylinder("PilotGloveR", (0.01, 0.21 + dy, 0.26 + dz), 0.034, 0.065, exterior, mats["leather"], axis=(0.0, 1.0, 0.0), vertices=10))
    parts.append(cylinder_between("PilotArmL_Upper", (-0.16, -0.23 + py_off, 0.46 + pz_off),
                                  (-0.22, -0.02 + py_off, 0.30 + pz_off), 0.042, exterior, mats["pilot_suit"], vertices=10))
    parts.append(cylinder_between("PilotArmL_Fore", (-0.22, -0.02 + py_off, 0.30 + pz_off),
                                  (-0.26, 0.24 + py_off, 0.33 + pz_off), 0.035, exterior, mats["pilot_suit"], vertices=10))
    parts.append(cylinder("PilotGloveL", (-0.26, 0.24 + py_off, 0.33 + pz_off), 0.033, 0.065, exterior, mats["leather"], axis=(0.0, 1.0, 0.0), vertices=10))
    parts.append(cylinder("PilotScarf", (0.0, -0.24 + py_off, 0.55 + pz_off), 0.075, 0.052, exterior, mats["pilot_scarf"], axis=(0.0, 0.0, 1.0), vertices=14))
    parts.append(cylinder("PilotNeck", (0.0, -0.23 + py_off, 0.59 + pz_off), 0.050, 0.056, exterior, mats["pilot_skin"], axis=(0.0, 0.0, 1.0), vertices=12))
    head_rings = []
    for hz, rx, ry in (
        (0.600, 0.068, 0.080), (0.645, 0.090, 0.102), (0.695, 0.094, 0.108),
        (0.742, 0.084, 0.098), (0.776, 0.054, 0.065), (0.790, 0.020, 0.024),
    ):
        head_rings.append([(rx * math.cos(a), -0.18 + py_off + ry * math.sin(a), hz + pz_off)
                           for a in (math.tau * i / 16 for i in range(16))])
    parts.append(loft("PilotHelmet", head_rings, exterior, mats["leather"], cap_start=True, cap_end=True, split_angle_deg=45.0))
    for s in (-1.0, 1.0):
        parts.append(cylinder(f"PilotGoggleLens_{s:+.0f}", (s * 0.029, -0.078 + py_off, 0.710 + pz_off),
                              0.020, 0.020, exterior, mats["cockpit_dark"], axis=(0.0, 1.0, 0.0), vertices=12))
    parts.append(loft("PilotOxygenMask", [
        [(0.040 * math.cos(a), -0.080 + py_off, 0.642 + pz_off + 0.038 * math.sin(a)) for a in (math.tau * i / 12 for i in range(12))],
        [(0.025 * math.cos(a), -0.038 + py_off, 0.630 + pz_off + 0.023 * math.sin(a)) for a in (math.tau * i / 12 for i in range(12))],
    ], exterior, mats["cockpit_dark"], cap_start=True, cap_end=True, split_angle_deg=45.0))
    parts.append(tube_from_points("PilotOxyHose", [
        (0.0, -0.042 + py_off, 0.625 + pz_off),
        (0.04, -0.045 + py_off, 0.52 + pz_off),
        (0.06, -0.09 + py_off, 0.42 + pz_off),
    ], 0.010, exterior, mats["cockpit_dark"], resolution=1))
    return join_meshes("CanopyFrameLegacy", parts, exterior)


def build_fallback_cockpit(cockpit: bpy.types.Collection, mats: dict[str, bpy.types.Material]) -> None:
    """Minimal fallback CockpitInterior + Needle* contract nodes."""
    root = empty("CockpitInterior", (0.0, 0.0, 0.0), cockpit)
    parts = [
        box("FallbackFloor", (0.0, 0.0, -0.08), (0.64, 1.25, 0.04), cockpit, mats["interior"]),
        box("FallbackPanel", (0.0, 0.55, 0.44), (0.50, 0.04, 0.36), cockpit, mats["cockpit_dark"],
            rotation=(math.radians(-8.0), 0.0, 0.0)),
        box("FallbackSeat", (0.0, -0.35, 0.22), (0.36, 0.32, 0.36), cockpit, mats["interior"]),
    ]
    static_mesh = join_meshes("CockpitStatic", parts, cockpit)
    parent_keep(static_mesh, root)

    needle_names = (
        "NeedleAirspeed", "NeedleAltimeter", "NeedleRpm",
        "NeedleManifold", "NeedleCoolant", "NeedleFuel", "NeedleOil",
    )
    for idx, name in enumerate(needle_names):
        x = (-1.5 + (idx % 4)) * 0.10
        z = 0.48 - (idx // 4) * 0.115
        n_obj = gauge_needle(name, (x, 0.52, z), 0.036, cockpit, mats["needle"])
        parent_keep(n_obj, root)


# ---------------------------------------------------------------------------
# Wheel wells, Split Flaps, Control Surfaces & Landing Gear (Z_min = -1.500 / -0.410)
# ---------------------------------------------------------------------------


def carve_and_build_mk14_wheel_wells(
    wing_obj: bpy.types.Object, mats: dict[str, bpy.types.Material], exterior: bpy.types.Collection
) -> list[bpy.types.Object]:
    """Carve recessed Spitfire circular wheel bays + leg troughs at shifted Mk XIVe coordinates."""
    bvh = make_bvh([wing_obj])
    well_parts: list[bpy.types.Object] = []
    wy_c = 1.62 + BASE_DY  # 1.875

    def _in_well(x: float, y: float, pad: float = 0.0) -> bool:
        ax = abs(x)
        if math.hypot(ax - 1.54, y - wy_c) < (0.285 + pad):
            return True
        if (0.64 - pad) < ax < (1.36 + pad):
            y_mid = (1.50 + BASE_DY) + 0.147 * (ax - 0.64)
            if abs(y - y_mid) < (0.095 + pad):
                return True
        return False

    bm = bmesh.new()
    bm.from_mesh(wing_obj.data)
    bm.faces.ensure_lookup_table()
    sub_edges = set()
    for f in bm.faces:
        if f.normal.z >= -0.35:
            continue
        ctr = f.calc_center_median()
        if _in_well(ctr.x, ctr.y, pad=0.14):
            for e in f.edges:
                sub_edges.add(e)
    if sub_edges:
        bmesh.ops.subdivide_edges(bm, edges=list(sub_edges), cuts=2, use_grid_fill=True)
        bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.faces.ensure_lookup_table()
    del_faces = [f for f in bm.faces if f.normal.z < -0.35 and _in_well(f.calc_center_median().x, f.calc_center_median().y, pad=-0.012)]
    if del_faces:
        bmesh.ops.delete(bm, geom=del_faces, context="FACES")
    # Snap boundary vertices of the carved circular cutout smoothly onto the exact wheel-well circle
    # so zero polygonal sawtooth edges peek past WheelWellRim.
    bm.edges.ensure_lookup_table()
    bm.verts.ensure_lookup_table()
    for v in bm.verts:
        if not any(e.is_boundary for e in v.link_edges):
            continue
        if v.co.z > -0.10:
            continue
        ax = abs(v.co.x)
        sign_v = -1.0 if v.co.x < 0.0 else 1.0
        dx_c = ax - 1.54
        dy_c = v.co.y - wy_c
        r_c = math.hypot(dx_c, dy_c)
        if 0.20 < r_c < 0.35:
            in_trough_mouth = (dx_c < -0.14 and abs(dy_c + 0.02) < 0.11)
            if not in_trough_mouth:
                nx = sign_v * (1.54 + dx_c / r_c * 0.298)
                ny = wy_c + dy_c / r_c * 0.298
                zlo_s, _ = _wing_surface_z(bvh, nx, ny)
                v.co.x = nx
                v.co.y = ny
                v.co.z = zlo_s
    bm.to_mesh(wing_obj.data)
    bm.free()
    wing_obj.data.update()

    for sign, sfx in ((-1.0, "L"), (1.0, "R")):
        cx, cy, rad = sign * 1.54, wy_c, 0.295
        z_lo_c, z_hi_c = _wing_surface_z(bvh, cx, cy)
        bay_roof_z = min(z_hi_c - 0.075, z_lo_c + 0.155)

        n_seg = 32
        liner_verts, liner_faces, roof_verts, lip_verts, lip_faces = [], [], [], [], []
        for i in range(n_seg):
            ang = math.tau * i / n_seg
            px = cx + rad * math.cos(ang)
            py = cy + rad * math.sin(ang)
            zlo, zhi = _wing_surface_z(bvh, px, py)
            z_bot = zlo - 0.002
            z_top = min(zhi - 0.075, zlo + 0.155)
            liner_verts.append((px, py, z_bot))
            liner_verts.append((px, py, z_top))
            roof_verts.append((px, py, z_top))
            px_i = cx + (rad - 0.006) * math.cos(ang)
            py_i = cy + (rad - 0.006) * math.sin(ang)
            px_o = cx + (rad + 0.048) * math.cos(ang)
            py_o = cy + (rad + 0.048) * math.sin(ang)
            zlo_o, _ = _wing_surface_z(bvh, px_o, py_o)
            lip_verts.append((px_i, py_i, z_bot - 0.004))
            lip_verts.append((px_o, py_o, zlo_o - 0.004))

        for i in range(n_seg):
            ni = (i + 1) % n_seg
            ang_mid = math.tau * (i + 0.5) / n_seg
            px_m = cx + rad * math.cos(ang_mid)
            py_m = cy + rad * math.sin(ang_mid)
            in_trough_gap = (
                (sign > 0 and px_m < cx - 0.16 and (wy_c - 0.15) < py_m < (wy_c + 0.10))
                or (sign < 0 and px_m > cx + 0.16 and (wy_c - 0.15) < py_m < (wy_c + 0.10))
            )
            a0, a1 = 2 * i, 2 * i + 1
            b0, b1 = 2 * ni, 2 * ni + 1
            if not in_trough_gap:
                liner_faces.append((a0, a1, b1, b0))
                lip_faces.append((a0, b0, b1, a1))

        roof_idx_start = len(liner_verts)
        liner_verts.append((cx, cy, bay_roof_z + 0.012))
        liner_verts.extend(roof_verts)
        for i in range(n_seg):
            ni = (i + 1) % n_seg
            liner_faces.append((roof_idx_start, roof_idx_start + 1 + ni, roof_idx_start + 1 + i))

        well_parts.append(mesh_object(f"WheelWellLiner_{sfx}", liner_verts, liner_faces, exterior, mats["wheel_well"], smooth=True))
        well_parts.append(mesh_object(f"WheelWellRim_{sfx}", lip_verts, lip_faces, exterior, mats["wheel_well_rib"], smooth=False))

        t_x0, t_x1 = sign * 0.64, sign * 1.36
        t_y0_a, t_y0_b = 1.40 + BASE_DY, 1.60 + BASE_DY
        t_y1_a, t_y1_b = 1.50 + BASE_DY, 1.70 + BASE_DY
        corners_2d = [(t_x0, t_y0_a), (t_x1, t_y1_a), (t_x1, t_y1_b), (t_x0, t_y0_b)]
        if sign < 0:
            corners_2d = list(reversed(corners_2d))
        tb_v, tt_v = [], []
        for px, py in corners_2d:
            zlo, zhi = _wing_surface_z(bvh, px, py)
            tb_v.append((px, py, zlo - 0.002))
            tt_v.append((px, py, min(zhi - 0.080, zlo + 0.135)))
        t_verts = tb_v + tt_v
        t_faces = [(7, 6, 5, 4), (0, 4, 5, 1), (2, 6, 7, 3)]
        t_faces.append((3, 7, 4, 0) if sign > 0 else (1, 5, 6, 2))
        well_parts.append(mesh_object(f"WheelWellTrough_{sfx}", t_verts, t_faces, exterior, mats["wheel_well"], smooth=False))

        for rx_off in (-0.13, 0.0, 0.13):
            rx = cx + sign * rx_off
            half_chord_rib = math.sqrt(max(0.01, (rad - 0.030) ** 2 - rx_off * rx_off))
            zlo_r, zhi_r = _wing_surface_z(bvh, rx, cy)
            z_roof = min(zhi_r - 0.080, zlo_r + 0.150)
            well_parts.append(box(f"WellRib_{sfx}_{rx_off:+.2f}", (rx, cy, z_roof - 0.018),
                                  (0.012, half_chord_rib * 1.84, 0.032), exterior, mats["wheel_well_rib"]))

        j_a = (sign * 1.24, 1.61 + BASE_DY, _wing_surface_z(bvh, sign * 1.24, 1.61 + BASE_DY)[0] + 0.098)
        j_mid = (sign * 0.94, 1.56 + BASE_DY, _wing_surface_z(bvh, sign * 0.94, 1.56 + BASE_DY)[0] + 0.088)
        j_b = (sign * 0.68, 1.52 + BASE_DY, _wing_surface_z(bvh, sign * 0.68, 1.52 + BASE_DY)[0] + 0.072)
        well_parts.append(cylinder_between(f"RetractJackBody_{sfx}", j_a, j_mid, 0.019, exterior, mats["wheel_well_rib"], vertices=10))
        well_parts.append(cylinder_between(f"RetractJackRod_{sfx}", j_mid, j_b, 0.010, exterior, mats["chrome"], vertices=10))

        for l_idx, (y_off, z_off) in enumerate(((0.0, 0.085), (0.018, 0.105))):
            pts = [
                (sign * 0.68, 1.44 + BASE_DY + y_off, _wing_surface_z(bvh, sign * 0.68, 1.44 + BASE_DY)[0] + z_off),
                (sign * 1.00, 1.49 + BASE_DY + y_off, _wing_surface_z(bvh, sign * 1.00, 1.49 + BASE_DY)[0] + z_off),
                (sign * 1.32, 1.52 + BASE_DY + y_off, _wing_surface_z(bvh, sign * 1.32, 1.52 + BASE_DY)[0] + z_off),
                (sign * 1.54, 1.41 + BASE_DY + y_off, _wing_surface_z(bvh, sign * 1.54, 1.41 + BASE_DY)[0] + z_off + 0.012),
                (sign * 1.72, 1.56 + BASE_DY + y_off, _wing_surface_z(bvh, sign * 1.72, 1.56 + BASE_DY)[0] + z_off + 0.012),
            ]
            well_parts.append(tube_from_points(f"WellHydLine{l_idx}_{sfx}", pts, 0.005, exterior, mats["hydraulic_brass"], resolution=1))

        well_parts.append(box(f"WellUplock_{sfx}", (cx + sign * 0.16, cy + 0.03, bay_roof_z - 0.020),
                              (0.050, 0.060, 0.028), exterior, mats["dark"]))

    return well_parts


def build_mk14_gear(
    am_grp: dict[str, list[dict]],
    bfp_grp: dict[str, list[dict]],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> None:
    """Build articulated Mk XIVe main landing gear (Z_min=-1.500 m) and retractable tailwheel (Z_min=-0.410 m)."""
    for side, suffix, sign in (("l", "L", -1.0), ("r", "R", 1.0)):
        strut_isls = shift_islands(bfp_grp[f"gear_main_{side}_strut"])
        tyre_isls = shift_islands(bfp_grp[f"gear_main_{side}_tyre"])
        door_isls = shift_islands(am_grp[f"gear_door_{side}"])

        strut_pts = [p for isl in strut_isls for p in isl["coords"]]
        top_z = max(p.z for p in strut_pts)
        top_pts = [p for p in strut_pts if p.z > top_z - 0.12]
        pivot = Vector((
            sum(p.x for p in top_pts) / len(top_pts),
            sum(p.y for p in top_pts) / len(top_pts),
            top_z,
        ))
        gear_empty = empty(f"GearMain{suffix}", pivot, exterior)

        # Compute squat so bottom of tyre lands at exactly Z = -1.500 m (matching aircraft.json 1.50)
        t_pts = [p for isl in tyre_isls for p in isl["coords"]]
        raw_z_min = min(p.z for p in t_pts)
        squat = -1.500 - raw_z_min

        upper_parts = []
        strut_obj = mh.make_mesh_from_islands(
            f"GearStrut{suffix}", strut_isls, exterior, mats["metal_strut"],
            pivot=pivot, decimate_ratio=1.0, split_angle_deg=42.0,
        )
        for v in strut_obj.data.vertices:
            if v.co.z < -0.56:
                v.co.z = -0.56
        strut_obj.data.update()
        upper_parts.append(strut_obj)

        # Articulated GearDoorsL/R parented to GearMainL/R
        if door_isls:
            door_obj = mh.make_mesh_from_islands(
                f"GearDoors{suffix}", door_isls, exterior, mats["airframe"],
                pivot=pivot, split_angle_deg=42.0,
            )
            set_part_tag(door_obj, 6)
            parent_keep(door_obj, gear_empty)

        wheel_center, wheel_spin_parts, brake_parts = mh.build_detailed_tyre_and_hub(
            suffix, sign, pivot, tyre_isls, squat, mats, exterior
        )

        # Oleo hardware shifted by (0, BASE_DY, BASE_DZ)
        p_top = Vector((sign * 0.612, 1.485 + BASE_DY, -0.360 + BASE_DZ))
        p_bot = Vector((sign * 0.732, 1.800 + BASE_DY, -1.160 + BASE_DZ))
        axis = (p_bot - p_top).normalized()
        length = (p_bot - p_top).length

        def along(t: float) -> Vector:
            return p_top + axis * (t * length)

        aft = Vector((0.0, -1.0, 0.0))
        aft = (aft - axis * aft.dot(axis)).normalized()
        out_dir = Vector((sign, 0.0, 0.0))
        out_dir = (out_dir - axis * out_dir.dot(axis)).normalized()
        in_dir = -out_dir

        oleo_upper: list[bpy.types.Object] = []
        oleo_lower: list[bpy.types.Object] = []
        oleo_lower.append(cylinder_between(f"OleoChromePiston_{suffix}", along(0.54), along(0.95), 0.032, exterior, mats["chrome"], vertices=16))
        oleo_upper.append(cylinder_between(f"OleoGlandSeal_{suffix}", along(0.62), along(0.67), 0.043, exterior, mats["dark"], vertices=16))

        lug_hi = along(0.60) + aft * 0.036
        knuckle = along(0.76) + aft * 0.125
        lug_lo = along(0.91) + aft * 0.034
        for side_off in (-0.016, 0.016):
            off_v = out_dir * side_off
            oleo_upper.append(cylinder_between(f"ScissorUpper_{suffix}_{side_off:+.2f}", lug_hi + off_v, knuckle + off_v, 0.009, exterior, mats["metal_strut"], vertices=8))
            oleo_lower.append(cylinder_between(f"ScissorLower_{suffix}_{side_off:+.2f}", knuckle + off_v, lug_lo + off_v, 0.009, exterior, mats["metal_strut"], vertices=8))
        brake_pts = [
            along(0.06) + aft * 0.040 + in_dir * 0.018,
            along(0.32) + aft * 0.044 + in_dir * 0.022,
            along(0.58) + aft * 0.048 + in_dir * 0.024,
            along(0.73) + aft * 0.098 + in_dir * 0.030,
            along(0.86) + aft * 0.082 + in_dir * 0.022,
            wheel_center - Vector((sign * 0.065, 0.0, 0.0)),
        ]
        oleo_upper.append(tube_from_points(f"BrakeHose_{suffix}", brake_pts, 0.0068, exterior, mats["dark"], resolution=1))
        for td in (0.24, 0.56):
            pa = along(td)
            pb = pa + out_dir * 0.055 + Vector((0.0, -0.015, 0.0))
            oleo_upper.append(cylinder_between(f"DoorBracket_{suffix}_{td:.2f}", pa, pb, 0.009, exterior, mats["metal_strut"], vertices=8))

        upper_parts.extend(oleo_upper)
        assembly = join_meshes(f"GearAssembly{suffix}", upper_parts, exterior)
        parent_keep(assembly, gear_empty)

        oleo_empty = empty(f"GearOleo{suffix}", wheel_center, exterior)
        parent_keep(oleo_empty, gear_empty)
        oleo_piston = join_meshes(f"GearOleoPiston{suffix}", oleo_lower + brake_parts, exterior)
        repivot_and_parent(oleo_piston, wheel_center, oleo_empty)

        wheel_empty = empty(f"GearWheel{suffix}", wheel_center, exterior)
        parent_keep(wheel_empty, oleo_empty)
        wheel_mesh = join_meshes(f"GearTyreHub{suffix}", wheel_spin_parts, exterior)
        repivot_and_parent(wheel_mesh, wheel_center, wheel_empty)

    # Retractable Mk XIV Tailwheel (Z_min = -0.410 m matching aircraft.json [-4.9, 0, 0.41])
    tail_pivot = Vector((0.0, -4.65, -0.06))
    tail_empty = empty("GearTail", tail_pivot, exterior)
    tail_wheel_center = Vector((0.0, -4.86, -0.275))  # R=0.135 -> Z_min = -0.410 m exact
    tail_parts = [
        cylinder_between("GearTailLeg", tail_pivot, (0.0, -4.82, -0.22), 0.030, exterior, mats["metal_strut"], vertices=12),
        cylinder_between("GearTailForkL", (-0.055, -4.82, -0.22), (-0.055, -4.86, -0.275), 0.013, exterior, mats["metal_strut"], vertices=8),
        cylinder_between("GearTailForkR", (0.055, -4.82, -0.22), (0.055, -4.86, -0.275), 0.013, exterior, mats["metal_strut"], vertices=8),
        cylinder_between("GearTailAxle", (-0.062, -4.86, -0.275), (0.062, -4.86, -0.275), 0.016, exterior, mats["metal_strut"], vertices=8),
    ]
    for side in (-1.0, 1.0):
        door = box(f"GearTailDoor_{side:+.0f}", (side * 0.052, -4.56, -0.095), (0.010, 0.24, 0.075),
                   exterior, mats["airframe"], rotation=(math.radians(-6.0), side * math.radians(16.0), 0.0))
        set_part_tag(door, 6)
        tail_parts.append(door)
    tail_assembly = join_meshes("GearAssemblyTail", tail_parts, exterior)
    repivot_and_parent(tail_assembly, tail_pivot, tail_empty)

    tail_wheel_empty = empty("GearWheelTail", tail_wheel_center, exterior)
    parent_keep(tail_wheel_empty, tail_empty)
    tw_verts, tw_faces = [], []
    r_in, r_out = 0.060, 0.135
    r_mid = 0.5 * (r_in + r_out)
    r_tube = 0.5 * (r_out - r_in)
    prof = [
        (0.042, r_in), (0.046, r_mid - 0.5 * r_tube), (0.036, r_mid + 0.45 * r_tube),
        (0.020, r_out - 0.004), (0.000, r_out), (-0.020, r_out - 0.004),
        (-0.036, r_mid + 0.45 * r_tube), (-0.046, r_mid - 0.5 * r_tube), (-0.042, r_in),
    ]
    n_seg, n_p = 20, len(prof)
    for si in range(n_seg):
        ang = math.tau * si / n_seg
        cy, cz = math.cos(ang), math.sin(ang)
        for px, pr in prof:
            tw_verts.append((tail_wheel_center.x + px, tail_wheel_center.y + pr * cy, tail_wheel_center.z + pr * cz))
    for si in range(n_seg):
        sn = (si + 1) % n_seg
        for pi in range(n_p - 1):
            tw_faces.append((si * n_p + pi, sn * n_p + pi, sn * n_p + pi + 1, si * n_p + pi + 1))
    tw_parts = [
        mesh_object("TailTyre", tw_verts, tw_faces, exterior, mats["tyre"], smooth=True, split_angle_deg=55.0),
        cylinder("TailHub", tail_wheel_center, 0.062, 0.086, exterior, mats["metal_hub"], axis=(1.0, 0.0, 0.0), vertices=20),
    ]
    tail_wheel_mesh = join_meshes("GearTyreHubTail", tw_parts, exterior)
    repivot_and_parent(tail_wheel_mesh, tail_wheel_center, tail_wheel_empty)


# ---------------------------------------------------------------------------
# 4K Geometry Buffer Baking
# ---------------------------------------------------------------------------


def bake_geometry_buffers(objects: list[bpy.types.Object], out_dir: str, size: int = 4096) -> None:
    import numpy as np

    collection = objects[0].users_collection[0]
    copies = []
    for obj in objects:
        airframe_slots = {i for i, m in enumerate(obj.data.materials) if m and m.name == "airframe"}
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

        if not copy.data.color_attributes.get("part_tag"):
            set_part_tag(copy, 1)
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
    scene.render.bake.margin = 14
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
        print(f"[spitfire-mk14] baked {out_npy} ({arr.shape})")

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


# ---------------------------------------------------------------------------
# Main build pipeline
# ---------------------------------------------------------------------------


def main() -> None:
    fast = os.environ.get("AIRCRAFT_FAST", "0") == "1"
    root = Path(__file__).resolve().parents[2]
    mh434_glb = root / "art" / "reference-models" / "spitfire-mk9-mh434-mgg8" / "source" / "supermarine-spitfire.glb"
    model_dir = root / "game" / "assets" / "aircraft" / ID / "model"
    source_dir = root / "art" / "aircraft" / ID
    texture_dir = model_dir / "textures"
    texture_dir.mkdir(parents=True, exist_ok=True)
    source_dir.mkdir(parents=True, exist_ok=True)

    # 1. Import verified CC0 1.0 MH434 mesh, strip materials/decals, classify islands
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=str(mh434_glb))

    pitch_rad = math.radians(mh.MH434_PITCH_DEG)
    m_rot = Matrix.Rotation(-pitch_rad, 4, "X") @ Matrix.Rotation(math.pi, 4, "Z")
    bfp_src = bpy.data.objects["blind_flying_panel"]
    sp_tip = max((m_rot @ bfp_src.matrix_world @ v.co for v in bfp_src.data.vertices), key=lambda p: p.y)
    shift = Vector((0.0, mh.NOSE_Y - sp_tip.y, mh.THRUST_Z - sp_tip.z))
    m_xform = Matrix.Translation(shift) @ m_rot

    for obj in list(bpy.context.scene.objects):
        if obj.type == "MESH":
            obj.data.transform(m_xform @ obj.matrix_world)
            obj.matrix_world = Matrix.Identity(4)

    am_grp = mh.classify_aerial_mast(mh.extract_islands(bpy.data.objects["aerial_mast"]))
    bfp_grp = mh.classify_bfp(mh.extract_islands(bpy.data.objects["blind_flying_panel"]))
    nav_green_isl = mh.extract_islands(bpy.data.objects["nav_green"])
    nav_red_isl = mh.extract_islands(bpy.data.objects["nav_red"])
    prop_blade_isls = shift_islands(bfp_grp["prop_blades"], 0.0, 0.0, BASE_DZ)

    # 2. Rebuild cleanly into Iron Skies collections & Mk XIVe contract nodes
    reset_scene()
    exterior = new_collection("EXTERIOR")
    cockpit = new_collection("COCKPIT")
    mats = create_materials(str(texture_dir))

    # --- Fuselage (`FuselageFront`, `FuselageCenter`, `FuselageRear`) ---
    # Omit sunken MH434 cockpit_door island so the port cockpit flank is a single clean skin.
    f_front, _f_center, _f_rear = build_and_slice_mk14_fuselage(
        shift_islands(am_grp["fuselage"]),
        [],
        mats,
        exterior,
    )

    # --- Wing, Split Flaps, Ailerons & Wheel Wells ---
    def fit_le_pivot(pts: list[Vector]) -> Vector:
        xs = [p.x for p in pts]
        x0, x1 = min(xs), max(xs)
        endpoints = []
        for frac in (0.10, 0.90):
            xt = x0 + frac * (x1 - x0)
            band = [p for p in pts if abs(p.x - xt) < 0.08] or sorted(pts, key=lambda p: abs(p.x - xt))[:16]
            max_y = max(p.y for p in band)
            le = [p for p in band if p.y > max_y - 0.015]
            endpoints.append(Vector((
                sum(p.x for p in le) / len(le),
                sum(p.y for p in le) / len(le),
                sum(p.z for p in le) / len(le),
            )))
        return 0.5 * (endpoints[0] + endpoints[1])

    def build_hinged(name: str, isls: list[dict], dec: float, tag_id: int) -> bpy.types.Object:
        all_pts = [p for isl in isls for p in isl["coords"]]
        pivot = fit_le_pivot(all_pts)
        obj = mh.make_mesh_from_islands(name, isls, exterior, mats["airframe"], pivot=pivot,
                                        decimate_ratio=dec, split_angle_deg=26.0)
        set_part_tag(obj, tag_id)
        return obj

    def build_split_flap(sfx: str, sign: float, isls: list[dict], dec: float):
        raw = mh.make_mesh_from_islands(f"FlapRaw_{sfx}", isls, exterior, mats["airframe"],
                                        pivot=Vector((0.0, 0.0, 0.0)), decimate_ratio=dec, split_angle_deg=180.0)
        bm_src = bmesh.new()
        bm_src.from_mesh(raw.data)
        bm_src.faces.ensure_lookup_table()
        lo_idx = {f.index for f in bm_src.faces if f.normal.z < -0.15}
        bm_src.free()

        upper_obj = raw.copy()
        upper_obj.data = raw.data.copy()
        upper_obj.name = f"WingFlapUpper_{sfx}"
        exterior.objects.link(upper_obj)
        bm_up = bmesh.new()
        bm_up.from_mesh(upper_obj.data)
        bm_up.faces.ensure_lookup_table()
        del_up = [f for f in bm_up.faces if f.index in lo_idx]
        if del_up:
            bmesh.ops.delete(bm_up, geom=del_up, context="FACES")
        bm_up.to_mesh(upper_obj.data)
        bm_up.free()
        upper_obj.data.update()
        set_part_tag(upper_obj, 1)

        bm_lo = bmesh.new()
        bm_lo.from_mesh(raw.data)
        bm_lo.faces.ensure_lookup_table()
        del_lo = [f for f in bm_lo.faces if f.index not in lo_idx]
        if del_lo:
            bmesh.ops.delete(bm_lo, geom=del_lo, context="FACES")
        bm_lo.verts.ensure_lookup_table()
        lo_pts = [v.co.copy() for v in bm_lo.verts]
        pivot = fit_le_pivot(lo_pts)
        bm_lo.to_mesh(raw.data)
        bm_lo.free()
        raw.data.update()
        for v in raw.data.vertices:
            v.co -= pivot
        raw.location = pivot
        raw.name = f"FlapOuter_{sfx}"
        for p in raw.data.polygons:
            p.use_smooth = True
        set_part_tag(raw, 5)

        back_obj = raw.copy()
        back_obj.data = raw.data.copy()
        back_obj.name = f"FlapBack_{sfx}"
        exterior.objects.link(back_obj)
        back_obj.data.materials.clear()
        back_obj.data.materials.append(mats["wheel_well"])
        bm_bk = bmesh.new()
        bm_bk.from_mesh(back_obj.data)
        for v in bm_bk.verts:
            v.co.z += 0.010
        bmesh.ops.reverse_faces(bm_bk, faces=bm_bk.faces)
        bm_bk.to_mesh(back_obj.data)
        bm_bk.free()
        back_obj.data.update()

        xs_all = [p.x for p in lo_pts]
        x_in, x_out = min(abs(x) for x in xs_all), max(abs(x) for x in xs_all)

        def sample_station(ax: float):
            xv = sign * ax
            band = [p for p in lo_pts if abs(p.x - xv) < 0.08] or sorted(lo_pts, key=lambda p: abs(p.x - xv))[:12]
            return max(band, key=lambda p: p.y), min(band, key=lambda p: p.y)

        bvh_up = make_bvh([upper_obj])

        def upper_z_at(xq: float, yq: float, z_fallback: float) -> float:
            hit, _, _, _ = bvh_up.ray_cast(Vector((xq, yq, 1.0)), Vector((0.0, 0.0, -1.0)), 2.5)
            return hit.z if hit is not None else z_fallback

        flap_parts = [raw, back_obj]
        bay_parts = []
        for k in range(6):
            frac = 0.08 + 0.84 * (k / 5.0)
            ax = x_in + frac * (x_out - x_in)
            p_le, p_te = sample_station(ax)
            chord = max(0.18, p_le.y - p_te.y)
            y_mid = 0.5 * (p_le.y + p_te.y) + 0.05
            z_lo = 0.5 * (p_le.z + p_te.z)
            z_top = upper_z_at(sign * ax, y_mid, z_lo + 0.08)
            z_rib_h = 0.014
            z_rib_c = min(z_lo + 0.044, z_top - 0.015 - 0.5 * z_rib_h)
            flap_parts.append(box(f"FlapRib_{sfx}_{k}", (sign * ax, y_mid, z_lo + 0.015),
                                  (0.012, chord * 0.72, 0.016), exterior, mats["wheel_well_rib"]))
            bay_parts.append(box(f"FlapBayRib_{sfx}_{k}", (sign * ax, y_mid, z_rib_c),
                                 (0.012, chord * 0.65, z_rib_h), exterior, mats["wheel_well_rib"]))

        n_bay = 8
        bay_v, bay_f, spar_v, spar_f = [], [], [], []
        for i in range(n_bay + 1):
            ax = x_in + 0.01 + (i / n_bay) * (x_out - x_in - 0.02)
            p_le, p_te = sample_station(ax)
            y_f = p_le.y - 0.01
            y_a = p_te.y + 0.07
            z_up_f = upper_z_at(sign * ax, y_f, p_le.z + 0.075)
            z_up_a = upper_z_at(sign * ax, y_a, p_te.z + 0.020)
            z_ceil_f = min(p_le.z + 0.064, z_up_f - 0.014)
            z_ceil_a = min(p_te.z + 0.014, z_up_a - 0.012)
            bay_v.extend([(sign * ax, y_f, z_ceil_f), (sign * ax, y_a, z_ceil_a)])
            spar_v.extend([(sign * ax, y_f, p_le.z + 0.008), (sign * ax, y_f, z_ceil_f)])
        for i in range(n_bay):
            a0, a1, b0, b1 = 2 * i, 2 * i + 1, 2 * (i + 1), 2 * (i + 1) + 1
            if sign > 0:
                bay_f.append((a0, b0, b1, a1))
                spar_f.append((a0, a1, b1, b0))
            else:
                bay_f.append((a0, a1, b1, b0))
                spar_f.append((a0, b0, b1, a1))
        bay_parts.append(mesh_object(f"FlapBayCeiling_{sfx}", bay_v, bay_f, exterior, mats["wheel_well"], smooth=False))
        bay_parts.append(mesh_object(f"FlapBaySpar_{sfx}", spar_v, spar_f, exterior, mats["wheel_well"], smooth=False))

        flap_obj = join_meshes(f"Flap{sfx}", flap_parts, exterior)
        return flap_obj, upper_obj, bay_parts

    _, flap_up_l, flap_bay_l = build_split_flap("L", -1.0, shift_islands(am_grp["flap_l"]), 0.14)
    _, flap_up_r, flap_bay_r = build_split_flap("R", 1.0, shift_islands(am_grp["flap_r"]), 0.14)

    # Tailplanes & Elevators (shifted aft by +0.095 Y to mate with enlarged Griffon tail)
    tail_dy = 0.095
    tp_obj = mh.make_mesh_from_islands("Tailplane", shift_islands(am_grp["tailplane"], dy=tail_dy),
                                       exterior, mats["airframe"], decimate_ratio=0.12, split_angle_deg=28.0)
    set_part_tag(tp_obj, 8)
    build_hinged("ElevatorL", shift_islands(am_grp["elevator_l"], dy=tail_dy), 0.14, 2)
    build_hinged("ElevatorR", shift_islands(am_grp["elevator_r"], dy=tail_dy), 0.14, 2)

    # Enlarged Broad Griffon Vertical Fin & Curved Horn-Balanced Rudder
    fin_obj, _ = build_griffon_fin_and_rudder(mats, exterior)

    # Wing & Wing-Root Fillets
    wing_obj = mh.make_mesh_from_islands("Wing", shift_islands(am_grp["wings"]),
                                         exterior, mats["airframe"], decimate_ratio=0.145, split_angle_deg=28.0)
    well_hw_parts = carve_and_build_mk14_wheel_wells(wing_obj, mats, exterior)
    # Straight-hinged ailerons re-lofted from MH434's wing + aileron envelope (shared with Mk IX).
    aileron_coves, aileron_fit = mh.rebuild_mh434_ailerons(
        wing_obj, shift_islands(am_grp["wings"]), shift_islands(am_grp["aileron_l"]),
        shift_islands(am_grp["aileron_r"]), exterior, mats["airframe"],
    )
    set_part_tag(wing_obj, 1)
    for cove in aileron_coves:
        set_part_tag(cove, 1)
    for res in aileron_fit.values():
        set_part_tag(res.obj, 5)

    fillets_obj = mh.make_mesh_from_islands("WingFillets", shift_islands(am_grp["fillets"]),
                                            exterior, mats["airframe"], decimate_ratio=0.40, split_angle_deg=45.0)
    set_part_tag(fillets_obj, 1)

    # Symmetrical Twin Deep Radiators, E-Wing 20 mm Hispanos + Teardrop Blisters, .50 M2 Ports, 12x Exhausts
    rad_af_parts, mk14_hw_parts = build_mk14_radiators_and_details(wing_obj, f_front, mats, exterior)

    # Pointed Griffon Spinner & 5-Blade 3.18 m Rotol Propeller
    spinner_obj, _, sp_hw_parts = build_griffon_propeller_and_spinner(prop_blade_isls, mats, exterior)

    # Pitot tube & Wingtip Nav Lights
    pitot_isls = [isl for isl in bfp_grp["pitot_and_aerial"] if abs(isl["ctr"].x) > 3.5]
    if pitot_isls:
        mk14_hw_parts.append(mh.make_mesh_from_islands("Pitot", shift_islands(pitot_isls), exterior, mats["gun_metal"], split_angle_deg=42.0))
    if nav_green_isl:
        mk14_hw_parts.append(mh.make_mesh_from_islands("NavGreen", shift_islands(nav_green_isl), exterior, mats["starboard_lens"], split_angle_deg=60.0))
    if nav_red_isl:
        mk14_hw_parts.append(mh.make_mesh_from_islands("NavRed", shift_islands(nav_red_isl), exterior, mats["port_lens"], split_angle_deg=60.0))

    # Consolidate ExteriorStatic & ExteriorHardware
    join_meshes("ExteriorStatic", [wing_obj, *aileron_coves, flap_up_l, flap_up_r, tp_obj, fin_obj, fillets_obj, spinner_obj] + rad_af_parts, exterior)
    join_meshes("ExteriorHardware", well_hw_parts + flap_bay_l + flap_bay_r + mk14_hw_parts + sp_hw_parts, exterior)

    # Clear Armoured Windscreen (`Canopy`), Framed Bubble `CanopyHood`, Exterior Cockpit (`CanopyFrameLegacy`)
    build_mk14_canopy(mats, exterior)
    build_exterior_cockpit_legacy(mats, exterior)
    build_fallback_cockpit(cockpit, mats)

    # Articulated Undercarriage (`GearMainL/R`, `GearOleoL/R`, `GearWheelL/R`, `GearDoorsL/R`, `GearTail`, `GearWheelTail`)
    build_mk14_gear(am_grp, bfp_grp, mats, exterior)

    # Contract Smoke Anchor
    empty("DamageSmokeAnchor", (0.0, 3.10, THRUST_Z + 0.05), exterior)

    # 3. Single 4K non-overlapping UV atlas for all `airframe` meshes + UVs for hardware
    painted = textured_objects(collection_objects(exterior), "airframe")
    atlas_unwrap(painted, margin=0.0040)
    others = [
        obj for obj in collection_objects(exterior) + collection_objects(cockpit)
        if obj.type == "MESH" and obj not in painted
    ]
    uv_unwrap_all(others)

    # 4. Bake 2K Cycles AO + 4K geometry buffers -> synthesize 4K PBR maps
    ao_path = str(texture_dir / "spitfire_mk14_camo_ao.png")
    if not fast:
        cache_dir = os.path.expanduser("~/.cache/iron-skies/agy-spitfire-mk14/skin_bake")
        os.makedirs(cache_dir, exist_ok=True)
        bake_atlas_ao(painted, ao_path, size=2048)
        shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))
        bake_geometry_buffers(painted, cache_dir, size=4096)

        subprocess.run(
            [
                "python3",
                str(Path(__file__).resolve().parent / "build_spitfire_mk14_skin.py"),
                cache_dir,
                str(texture_dir),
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

    for obj in collection_objects(exterior):
        if obj.type == "MESH" and (attr := obj.data.color_attributes.get("part_tag")):
            obj.data.color_attributes.remove(attr)

    # 5. Scene metadata, save .blend & export LOD0 GLB
    scene = bpy.context.scene
    scene["aircraft_id"] = ID
    scene["display_name"] = "Supermarine Spitfire F Mk XIVe"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG/eye"
    scene["model_variant"] = "F Mk XIVe (No. 610 Sqn DW-D RB159, mid-1944, CC0 MH434 base)"

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = str(source_dir / f"{ID}.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)

    glb_path = str(model_dir / f"{ID}_lod0.glb")
    objects = collection_objects(exterior) + collection_objects(cockpit)
    export_glb(glb_path, objects)

    total_tris = 0
    for obj in objects:
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            total_tris += len(obj.data.loop_triangles)
    print(f"Wrote {glb_path} ({total_tris} tris)")
    print(f"Wrote {blend_path}")


def shift_gun_ports_from_blend() -> None:
    """Shift the 2 inboard .50 M2 flush ports in `ExteriorHardware` from |X|=1.15 to |X|=1.83 m."""
    root = Path(__file__).resolve().parents[2]
    blend_path = str(root / "art" / "aircraft" / ID / f"{ID}.blend")
    glb_path = str(root / "game" / "assets" / "aircraft" / ID / "model" / f"{ID}_lod0.glb")
    bpy.ops.wm.open_mainfile(filepath=blend_path)

    es = bpy.data.objects["ExteriorStatic"]
    es.data.calc_loop_triangles()
    verts = [es.matrix_world @ v.co for v in es.data.vertices]
    tris = [tuple(t.vertices) for t in es.data.loop_triangles]
    bvh_w = BVHTree.FromPolygons(verts, tris, all_triangles=True)

    hw = bpy.data.objects["ExteriorHardware"]
    bm = bmesh.new()
    bm.from_mesh(hw.data)
    bm.verts.ensure_lookup_table()
    seen: set[bmesh.types.BMVert] = set()
    moved = 0
    for v in bm.verts:
        if v in seen:
            continue
        stack = [v]
        seen.add(v)
        comp: list[bmesh.types.BMVert] = []
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for e in cur.link_edges:
                other = e.other_vert(cur)
                if other not in seen:
                    seen.add(other)
                    stack.append(other)
        if len(comp) not in (20, 24):
            continue
        xs = [p.co.x for p in comp]
        ys = [p.co.y for p in comp]
        zs = [p.co.z for p in comp]
        cx = 0.5 * (min(xs) + max(xs))
        cy_max = max(ys)
        cz = 0.5 * (min(zs) + max(zs))
        if not (abs(abs(cx) - 1.15) < 0.05 and 2.35 < cy_max < 2.50):
            continue
        sign = -1.0 if cx < 0.0 else 1.0
        ix = sign * 1.83
        hits = []
        for z_i in range(-40, 10, 2):
            h, _, _, _ = bvh_w.ray_cast(Vector((ix, 3.5, z_i / 100.0)), Vector((0.0, -1.0, 0.0)), 3.0)
            if h is not None:
                hits.append(h)
        le_pt = max(hits, key=lambda p: p.y)
        is_bore = len(comp) == 20
        target_y_max = le_pt.y + (0.015 if is_bore else 0.012)
        delta = Vector((ix - cx, target_y_max - cy_max, le_pt.z - cz))
        for p in comp:
            p.co += delta
        moved += 1
        if is_bore:
            print(
                f"[spitfire-mk14] .50 M2 port {('L' if sign < 0 else 'R')} |X|=1.83 -> "
                f"tip Body=({target_y_max:.3f}, {ix:.3f}, {-le_pt.z:.3f})"
            )

    assert moved == 4, f"Expected 4 MgPortRing/MgPortBore islands, moved {moved}"
    bm.to_mesh(hw.data)
    bm.free()
    hw.data.update()

    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    objects = (collection_objects(bpy.data.collections["EXTERIOR"])
               + collection_objects(bpy.data.collections["COCKPIT"]))
    export_glb(glb_path, objects)
    print(f"Wrote {glb_path}")
    print(f"Wrote {blend_path}")


if __name__ == "__main__":
    cli_args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if "--shift-gun-ports-from-blend" in cli_args:
        shift_gun_ports_from_blend()
    else:
        main()
