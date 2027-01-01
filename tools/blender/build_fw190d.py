"""Build the photoreal Focke-Wulf Fw 190 D-9 ("Dora") exterior from the CC0 mgg8 base mesh.

Reproducible pipeline:
  1. Imports the CC0 1.0 Fw 190 A-8/R6 mesh by `mgg8`
     (`art/reference-models/fw190-a8r6-mgg8/focke-wulf_fw_190_a-8r6.glb`),
     strips all third-party materials/textures and 20 old 3D decal/swastika
     islands, levels from its 11.84 deg three-point stance into the Iron Skies
     Blender frame (+Y nose, +X starboard, +Z up, origin at cockpit eye 4.35 m
     aft of spinner tip), and preserves all `build_fw190d9_cockpit.py`
     compatibility exports (`SPINNER_TIP_Y`, `WINDSCREEN_S`, `CANOPY_REAR_S`,
     `SILL_Z`, `FUSELAGE_TOP`, `canopy_ring`, `canopy_profile`, `_y`).
  2. Converts the airframe into an authentic Fw 190 D-9 ("Dora"):
     - Elongated Jumo 213A-1 inverted V-12 inline nose cowling (+0.65 m ahead
       of the firewall) seamlessly lofted from the cut firewall ring forward to
       a circular annular radiator housing (`Y = 3.99..4.03 m`), 12 hinged
       annular cooling gills, recessed radial radiator matrix + 24 cooling
       vanes, 6+6 side exhaust stubs in recessed fairing troughs, starboard
       supercharger air scoop, twin upper MG 131 breech bulges & recessed blast
       troughs + muzzles (`Y = 3.97 m`), and ventral Jumo oil-cooler chin.
     - +0.55 m rear fuselage extension plug ahead of the empennage and an
       enlarged, broader-chord Ta 152-style vertical `Fin` and `Rudder`
       (`Z_max = 1.61 m`, trailing edge `Y = -5.85 m`, overall length `10.20 m`).
     - Long conical `Spinner` (`Y = 3.99..4.35 m`) and 3.50 m wide-blade
       VS 111 wooden paddle `Propeller` (`PropBlade0..2` at `PROP_Y = 4.05 m`).
     - Open cockpit bay with tapered `SillSkirt` aligned cleanly around the
       untouched `fw190-d9_cockpit.glb` (zero poke-through), blown sliding
       Erla canopy hood (`Canopy` / `CanopyHood`) + `CanopyFrameLegacy`.
     - Crisp wings (`10.50 m` span) with flush wing-root 20 mm MG 151/20
       cannon barrels (`|X| = 1.08 m`, outboard A-8 blisters removed), carved
       RLM 02 circular wheel wells + leg troughs, articulated wide-track
       `GearMainL/R` / `GearOleoL/R` / `GearWheelL/R` / `GearDoorsL/R`
       (`Z_min = -2.17 m`) and `GearTail` / `GearWheelTail` (`Z_min = -1.02 m`),
       ETC 504 centreline bomb/drop-tank rack, pitot, aerials, and nav lights.
  3. Packs all `airframe` surfaces into a single 4K UV atlas, bakes 2K Cycles AO
     and 4K world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`), and
     synthesizes original 4K PBR maps (`fw190d_paint_albedo.png`,
     `fw190d_camo_normal.png`, `fw190d_camo_orm.png`, `fw190d_camo_ao.png`)
     via `build_fw190d_skin.py` (Protected ADR-0015).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_fw190d.py

Fast geometry-only test (skips 4K texture bakes):
    AIRCRAFT_FAST=1 flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_fw190d.py

Outputs:
    game/assets/aircraft/fw190-d9/model/fw190-d9_lod0.glb
    art/aircraft/fw190-d9/fw190-d9.blend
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
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from aircraft_blueprint import Blueprint  # noqa: E402
from aircraft_common import (  # noqa: E402
    airfoil_loop,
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
from skin_closure import close_skin  # noqa: E402
from aircraft_paint import (  # noqa: E402
    atlas_unwrap,
    bake_atlas_ao,
    textured_objects,
)
import build_fw190 as fw8  # noqa: E402


# ---------------------------------------------------------------------------
# Authoritative D-9 dimensions & compatibility exports (cockpit untouched)
# ---------------------------------------------------------------------------

ID = "fw190-d9"
SPAN = 10.50
SPAN_HALF = SPAN / 2.0
LENGTH = 10.20

# Origin is the fixed cockpit eye, 4.35 m aft of the spinner tip (tier A).
SPINNER_TIP_Y = 4.35
THRUST_Z = 0.0
BP = Blueprint("fw190-d9", nose_y=SPINNER_TIP_Y, thrust_z=THRUST_Z)


def _y(s: float) -> float:
    """Model Y of a station measured aft of the spinner tip."""
    return SPINNER_TIP_Y - s


def _z(rel: float) -> float:
    """Model Z of a height measured from the thrust line."""
    return THRUST_Z + rel


SPINNER_BACK_S = 0.62
PROP_S = 0.50
WINDSCREEN_S = 3.72
CANOPY_REAR_S = 4.92
FIN_LE_S = 8.45
RUDDER_HINGE_S = 9.645
FUSELAGE_END_S = 10.20
SILL_Z = _z(0.70)

_LEGACY_FUSELAGE_TOP = None
_LEGACY_CANOPY_TOP = None


def _ensure_legacy_curves():
    global _LEGACY_FUSELAGE_TOP, _LEGACY_CANOPY_TOP
    if _LEGACY_FUSELAGE_TOP is None:
        _LEGACY_FUSELAGE_TOP = BP.top_curve(
            windows=[(_y(3.55), _y(4.98)), (_y(FIN_LE_S - 0.05), _y(10.4))],
            anchors=[
                (_y(3.50), _z(0.72)), (_y(3.72), SILL_Z), (_y(4.60), SILL_Z),
                (_y(4.98), _z(0.84)), (_y(5.30), _z(0.79)), (_y(6.00), _z(0.66)),
                (_y(6.60), _z(0.55)), (_y(7.20), _z(0.44)), (_y(7.80), _z(0.43)),
                (_y(FIN_LE_S), _z(0.57)), (_y(FUSELAGE_END_S), _z(0.34)),
            ],
            radius=2,
        )
        _LEGACY_CANOPY_TOP = BP.top_curve(radius=1)


def FUSELAGE_TOP(y: float) -> float:
    _ensure_legacy_curves()
    return _LEGACY_FUSELAGE_TOP(y)


def CANOPY_TOP(y: float) -> float:
    _ensure_legacy_curves()
    return _LEGACY_CANOPY_TOP(y)


def canopy_ring(y, width, top, base, count=21, exponent=2.7):
    """D-9 canopy ring compatibility helper used by build_fw190d9_cockpit.py."""
    power = 2.0 / exponent
    ring = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        c, s = math.cos(theta), math.sin(theta)
        x = width * math.copysign(abs(c) ** power, c)
        z = base + (top - base) * (abs(s) ** power)
        ring.append((x, y, z))
    return ring


CANOPY_WIDTH = [
    (3.72, 0.17), (3.84, 0.24), (4.00, 0.285), (4.20, 0.30),
    (4.45, 0.30), (4.65, 0.285), (4.80, 0.25), (4.92, 0.15),
]


def canopy_profile(y: float) -> tuple[float, float]:
    s = BP.s(y)
    width = CANOPY_WIDTH[-1][1]
    for (s0, w0), (s1, w1) in zip(CANOPY_WIDTH, CANOPY_WIDTH[1:]):
        if s0 <= s <= s1:
            width = w0 + (w1 - w0) * (s - s0) / (s1 - s0)
            break
    else:
        if s < CANOPY_WIDTH[0][0]:
            width = CANOPY_WIDTH[0][1]
    top = max(CANOPY_TOP(y), FUSELAGE_TOP(y) + 0.04)
    return width, top


# ---------------------------------------------------------------------------
# D-9 mgg8 alignment & frame constants
# ---------------------------------------------------------------------------

# Shift mgg8 center airframe aft by -0.22 m so windscreen base lands at Y=+0.633
# (matching fw190-d9_cockpit.glb HoodPane max Y=0.630, CockpitStructure max Y=0.644)
# and wing root leading edge lands at Y=+1.89 m (matching aircraft.json MG 151/20 Y=1.90).
BASE_DY = -0.22
PLUG_SHIFT_Y = -0.55  # +0.55 m aft fuselage plug behind Y=-2.25

FUSELAGE_CUT_FRONT_Y = 0.72
FUSELAGE_CUT_REAR_Y = -0.82
FIREWALL_Y = 1.55
NOSE_LIP_Y = 3.74
RUDDER_HINGE_Y = -5.295
CANOPY_HOOD_SPLIT_Y = 0.18

PROP_Y = _y(PROP_S)  # 3.85 m
PROP_RADIUS = 1.75   # 3.50 m VS 111 three-blade propeller

# Ground contact heights preserved from aircraft.json:
# main wheel bottom Z_min = -2.17 m, tail wheel bottom Z_min = -1.02 m.
MAIN_WHEEL_Z_MIN = -2.170
TAIL_WHEEL_Z_MIN = -1.020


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


def shift_islands(islands: list[dict], dx: float = 0.0, dy: float = BASE_DY, dz: float = 0.0, sx: float = 1.0) -> list[dict]:
    d = Vector((dx, dy, dz))
    out = []
    for isl in islands:
        coords = [Vector((p.x * sx + d.x, p.y + d.y, p.z + d.z)) for p in isl["coords"]]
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


def tapered_tube(name, p0, p1, r0, r1, collection, mat, segments=12):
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


def _wing_surface_z(bvh: BVHTree, x: float, y: float) -> tuple[float, float]:
    h_lo, _, _, _ = bvh.ray_cast(Vector((x, y, -2.0)), Vector((0.0, 0.0, 1.0)), 4.0)
    h_hi, _, _, _ = bvh.ray_cast(Vector((x, y, 2.0)), Vector((0.0, 0.0, -1.0)), 4.0)
    return (h_lo.z if h_lo is not None else -0.40, h_hi.z if h_hi is not None else -0.10)


# ---------------------------------------------------------------------------
# Materials
# ---------------------------------------------------------------------------


def create_materials(texture_dir: str) -> dict[str, bpy.types.Material]:
    paint_path = os.path.join(texture_dir, "fw190d_paint_albedo.png")
    normal_path = os.path.join(texture_dir, "fw190d_camo_normal.png")
    orm_path = os.path.join(texture_dir, "fw190d_camo_orm.png")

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
        "prop_blade": material("prop_blade", (0.024, 0.030, 0.024), roughness=0.40, metallic=0.06),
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
        "rad_core": material("rad_core", (0.042, 0.040, 0.036), roughness=0.72, metallic=0.45),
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
# Fuselage: Jumo 213A nose + cockpit bay + +0.55 m aft extension plug
# ---------------------------------------------------------------------------


def _jumo_cross_section(
    base_pt: Vector,
    t: float,
    y_val: float,
) -> Vector:
    """Morph a firewall boundary point (t=0, Y=1.55) into the authentic full-diameter
    Fw 190 D-9 Jumo 213A inline cowling and circular annular radiator ring (Huber 3-view)."""
    ang = math.atan2(base_pt.z, base_pt.x)
    ca, sa = math.cos(ang), math.sin(ang)

    # Exact Huber Fw 190 D-9 station profile (Y = 1.55 -> 3.74):
    # - Y=1.55..1.76: crisp step down from the raised MG 131 breech cover (z_top ~0.72 -> 0.625)
    # - Y=1.76..3.13: sleek full-diameter Jumo 213A cowling (half_w 0.612->0.560, z_top 0.625->0.558, z_bot -0.654->-0.568)
    # - Y=3.13..3.34: recessed radiator exhaust collar under the 12 hinged annular cooling flaps (R=0.542)
    # - Y=3.34..3.74: full-diameter circular annular radiator barrel (R=0.562 -> 1.124 m dia) + bullnose lip
    if y_val < 3.12:
        u = max(0.0, min(1.0, (y_val - FIREWALL_Y) / (3.12 - FIREWALL_Y)))
        half_w = 0.625 - 0.065 * u
        # Smooth convex transition from MG 131 breech cover (Y=1.55, z=0.650) onto the sleek
        # gently-sloped Jumo 213A upper cowling (spec 0140, NMUSAF W.Nr. 601088 DSLR profile).
        cover_rise = 1.0 - smoothstep_scalar(1.55, 2.20, y_val)
        z_top = (0.614 - 0.056 * u) + 0.036 * cover_rise
        z_bot = -0.665 + 0.097 * u
        n_upper = 2.25 - 0.25 * u
        n_lower = 2.15 - 0.15 * u
    elif y_val < 3.34:
        # Recessed inner exhaust barrel behind the 12 hinged annular radiator cooling gills
        half_w = 0.542
        z_top = 0.542
        z_bot = -0.542
        n_upper = 2.0
        n_lower = 2.0
    else:
        # Full-diameter circular annular radiator barrel (R=0.562 m, 1.124 m diameter) with
        # Huber's generous quarter-round bullnose leading lip (Y=3.56..3.74)
        if y_val <= 3.56:
            r_rad = 0.562
        else:
            v = max(0.0, min(1.0, (y_val - 3.56) / (NOSE_LIP_Y - 3.56)))
            # Quarter-ellipse bullnose from R=0.562 at Y=3.56 to R=0.460 at Y=3.74 (authentic wide annular radiator lip)
            r_rad = 0.460 + 0.102 * math.sqrt(max(0.0, 1.0 - v * v))
        half_w = r_rad
        z_top = r_rad
        z_bot = -r_rad
        n_upper = 2.0
        n_lower = 2.0

    if sa >= 0.0:
        n_exp = n_upper
        rx = half_w
        rz = z_top
    else:
        n_exp = n_lower
        rx = half_w
        rz = -z_bot

    p_exp = 2.0 / n_exp
    xt = rx * math.copysign(abs(ca) ** p_exp, ca)
    zt = rz * math.copysign(abs(sa) ** p_exp, sa)

    # Blend smoothly from exact firewall loop at t=0 -> target Jumo section by Y=1.82
    w_blend = smoothstep_scalar(0.0, 0.14, t)
    x = base_pt.x * (1.0 - w_blend) + xt * w_blend
    z = base_pt.z * (1.0 - w_blend) + zt * w_blend

    # Subtle narrow twin MG 131 blast troughs along upper cowl deck (Y=1.74..3.00, |X|=0.155 m),
    # stopping cleanly BEHIND the cooling gills so the circular annular radiator stays untouched.
    if sa > 0.55 and 1.72 <= y_val <= 3.04:
        ax = abs(x)
        d_tr = abs(ax - 0.155)
        if d_tr < 0.032:
            ty = smoothstep_scalar(1.72, 1.84, y_val) * (1.0 - smoothstep_scalar(2.75, 3.04, y_val))
            tr = 1.0 - (d_tr / 0.032) ** 2
            z -= 0.022 * ty * tr

    return Vector((x, y_val, z))


def build_and_slice_d9_fuselage(
    fuse_isls: list[dict],
    aft_spine_isls: list[dict],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[bpy.types.Object, bpy.types.Object, bpy.types.Object]:
    """Convert mgg8 fuselage into Fw 190 D-9 with Jumo 213A nose, open cockpit bay, and +0.55 m aft plug."""
    raw = fw8.make_mesh_from_islands(
        "FuselageIntact",
        fuse_isls,
        exterior,
        mats["airframe"],
        decimate_ratio=0.20,
        split_angle_deg=180.0,
    )

    bm = bmesh.new()
    bm.from_mesh(raw.data)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    # 1. Cut off forward BMW 801 nose ahead of FIREWALL_Y = 1.62
    bmesh.ops.bisect_plane(
        bm,
        geom=list(bm.verts) + list(bm.edges) + list(bm.faces),
        plane_co=(0.0, FIREWALL_Y, 0.0),
        plane_no=(0.0, 1.0, 0.0),
        clear_outer=True,
        clear_inner=False,
    )
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    # 2. Apply +0.55 m aft fuselage extension plug behind Y = -2.20,
    #    gently refine forward MG 131 breech crown (Y=0.80..1.55 -> Huber z_top ~0.720),
    #    and ensure tailcone smoothly tapers into the vertical rudder post (Y=-5.295, Z_bot=-0.148).
    for v in bm.verts:
        p = v.co
        if p.y < -2.20:
            t_plug = smoothstep_scalar(2.20, 3.25, -p.y)
            p.y += PLUG_SHIFT_Y * t_plug

        # Smoothly contour the MG 131 breech cover (Y=0.65..1.55) to the NMUSAF D-9 upper deck
        # (z_top 0.728 at windscreen base Y=0.65 -> 0.650 at firewall Y=1.55, zero stair-step),
        # while keeping cockpit bay Y <= 0.64 and windscreen contact untouched.
        if p.y > 0.65 and p.z > 0.45:
            wy_n = smoothstep_scalar(0.65, 0.78, p.y)
            wz_n = smoothstep_scalar(0.45, 0.60, p.z)
            t_deck = max(0.0, min(1.0, (p.y - 0.65) / (FIREWALL_Y - 0.65)))
            deck_z = 0.728 - 0.078 * t_deck
            # Subtle twin MG 131 breech blisters around |X|=0.145 m
            blister = (
                0.012
                * math.exp(-((abs(p.x) - 0.145) / 0.070) ** 2)
                * smoothstep_scalar(0.82, 1.10, p.y)
                * (1.0 - smoothstep_scalar(1.38, 1.55, p.y))
            )
            target_z = min(p.z, deck_z + blister)
            p.z = p.z + (target_z - p.z) * wy_n * wz_n

        # Trim excess mgg8 A-8 belly pylon bulge under center wing (Y in [-0.55, +1.55], Z < -0.58)
        # smoothly to the clean Fw 190 D-9 belly contour (Z_min ~ -0.672, 63 cm below cockpit floor)
        if -0.55 <= p.y <= 1.55 and p.z < -0.58:
            wy_b = smoothstep_scalar(-0.55, -0.10, p.y) * (1.0 - smoothstep_scalar(1.15, 1.55, p.y))
            wz_b = 1.0 - smoothstep_scalar(-0.72, -0.58, p.z)
            target_zb = max(p.z, -0.672)
            p.z = p.z + (target_zb - p.z) * wy_b * wz_b

        # Taper stretched aft dorsal spine cleanly to the slender D-9 turtledeck all the way
        # into the fin root (strictly aft of cockpit bulkhead Y <= -0.95; no upward bump at -3.8 m).
        if p.y <= -0.95 and p.z > 0.34:
            wy_s = smoothstep_scalar(0.95, 1.55, -p.y)
            wz_s = smoothstep_scalar(0.34, 0.48, p.z)
            drop_s = 0.045 + 0.015 * smoothstep_scalar(3.10, 3.85, -p.y)
            p.z -= drop_s * wy_s * wz_s

        # Gently raise rear-most tailcone belly aft of Y=-4.55 to meet Huber's rudder bottom (-0.148 m)
        if p.y < -4.55 and p.z < 0.05:
            wt = smoothstep_scalar(4.55, 5.295, -p.y)
            p.z += 0.036 * wt * (1.0 - smoothstep_scalar(-0.15, 0.05, p.z))

        # Slight cockpit sidewall flare around untouched CockpitStructure (|X| <= 0.320)
        if -0.82 <= p.y <= 0.68 and 0.05 <= p.z <= 0.66 and abs(p.x) > 0.20:
            wy = smoothstep_scalar(-0.82, -0.64, p.y) * (1.0 - smoothstep_scalar(0.54, 0.68, p.y))
            wz = smoothstep_scalar(0.05, 0.24, p.z) * (1.0 - smoothstep_scalar(0.56, 0.68, p.z))
            sx = 1.0 if p.x >= 0.0 else -1.0
            env_req = 0.355 if p.y > -0.30 else (0.355 - 0.04 * (-0.30 - p.y) / 0.52)
            target_x = max(abs(p.x), env_req)
            p.x = sx * (abs(p.x) + (target_x - abs(p.x)) * wy * wz)

    # 2b. Trim rear fuselage cleanly at the vertical rudder post (Y = RUDDER_HINGE_Y = -5.295)
    #     so nothing bulges aft of the rudder hinge line, and cap the vertical rudder post.
    bmesh.ops.bisect_plane(
        bm,
        geom=list(bm.verts) + list(bm.edges) + list(bm.faces),
        plane_co=(0.0, RUDDER_HINGE_Y, 0.0),
        plane_no=(0.0, -1.0, 0.0),
        clear_outer=True,
        clear_inner=False,
    )
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    tail_cap_edges = [
        e for e in bm.edges
        if e.is_boundary and abs(e.verts[0].co.y - RUDDER_HINGE_Y) < 0.015 and abs(e.verts[1].co.y - RUDDER_HINGE_Y) < 0.015
    ]
    if tail_cap_edges:
        bmesh.ops.holes_fill(bm, edges=tail_cap_edges, sides=0)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    # 3. Cut clean cockpit bay opening (Y in [-0.74, +0.62], |X| < 0.31, Z > -0.10)
    #    so CockpitStructure sits inside with zero deck or sidewall clipping.
    for y_p in (-0.72, 0.0, 0.62):
        geom_y = [f for f in bm.faces if abs(f.calc_center_median().y - y_p) < 0.30 and f.calc_center_median().z > 0.32]
        if geom_y:
            sv = list({v for f in geom_y for v in f.verts})
            se = list({e for f in geom_y for e in f.edges})
            bmesh.ops.bisect_plane(bm, geom=sv + se + geom_y, plane_co=(0.0, y_p, 0.0), plane_no=(0.0, 1.0, 0.0))
    bm.faces.ensure_lookup_table()
    # Select by extent, not by centre: a long flank triangle centred low would stay uncut and
    # stand above the rim as a tooth in the pilot's side window.
    z_geom = [
        f for f in bm.faces
        if max(v.co.z for v in f.verts) > 0.45 and max(v.co.y for v in f.verts) > -0.76 and min(v.co.y for v in f.verts) < 0.66
    ]
    if z_geom:
        sv = list({v for f in z_geom for v in f.verts})
        se = list({e for f in z_geom for e in f.edges})
        bmesh.ops.bisect_plane(bm, geom=sv + se + z_geom, plane_co=(0.0, 0.0, 0.45), plane_no=(0.0, 0.0, 1.0))
    bm.faces.ensure_lookup_table()

    drop_cockpit = [
        f for f in bm.faces
        if (-0.72 <= f.calc_center_median().y <= 0.62 and f.calc_center_median().z > 0.445)
        or (-0.72 <= f.calc_center_median().y <= 0.62 and abs(f.calc_center_median().x) < 0.315 and f.calc_center_median().z > -0.12)
    ]
    if drop_cockpit:
        bmesh.ops.delete(bm, geom=drop_cockpit, context="FACES")

    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    # 4. Seamlessly loft the Jumo 213A cowling directly from the firewall boundary loop!
    fw_edges = [
        e for e in bm.edges
        if e.is_boundary and abs(e.verts[0].co.y - FIREWALL_Y) < 0.015 and abs(e.verts[1].co.y - FIREWALL_Y) < 0.015
    ]
    if fw_edges:
        # Walk connected boundary edges into an ordered closed loop
        adj: dict[int, list[bmesh.types.BMVert]] = {}
        v_lookup: dict[int, bmesh.types.BMVert] = {}
        for e in fw_edges:
            a, b = e.verts[0], e.verts[1]
            v_lookup[a.index] = a
            v_lookup[b.index] = b
            adj.setdefault(a.index, []).append(b)
            adj.setdefault(b.index, []).append(a)

        start_idx = max(v_lookup.keys(), key=lambda idx: v_lookup[idx].co.z)
        loop_verts = [v_lookup[start_idx]]
        visited = {start_idx}
        cur = start_idx
        while True:
            nxt = [nb for nb in adj.get(cur, []) if nb.index not in visited]
            if not nxt:
                break
            loop_verts.append(nxt[0])
            visited.add(nxt[0].index)
            cur = nxt[0].index

        if len(loop_verts) >= 16:
            # Ensure counter-clockwise orientation looking aft (+Y -> -Y)
            signed_area = 0.0
            for i in range(len(loop_verts)):
                p0 = loop_verts[i].co
                p1 = loop_verts[(i + 1) % len(loop_verts)].co
                signed_area += p0.x * p1.z - p1.x * p0.z
            if signed_area < 0.0:
                loop_verts.reverse()

            base_pts = [v.co.copy() for v in loop_verts]
            n_ring = len(loop_verts)
            n_stations = 22
            prev_ring = loop_verts

            # Explicit Y stations with crisp step transitions at cooling gills (3.12..3.34)
            # and smooth bullnose rounding across the circular annular radiator lip (3.56..3.74)
            y_stations = [
                1.64, 1.76, 1.92, 2.16, 2.44, 2.72, 2.96, 3.11,
                3.13, 3.24, 3.33, 3.35, 3.46, 3.56, 3.63, 3.69, 3.740,
            ]
            for y_val in y_stations:
                t = (y_val - FIREWALL_Y) / (NOSE_LIP_Y - FIREWALL_Y)
                cur_ring = [bm.verts.new(_jumo_cross_section(bp, t, y_val)) for bp in base_pts]
                for i in range(n_ring):
                    j = (i + 1) % n_ring
                    try:
                        bm.faces.new((prev_ring[i], prev_ring[j], cur_ring[j], cur_ring[i]))
                    except ValueError:
                        pass
                prev_ring = cur_ring

            # Thick smooth rolled annular radiator intake lip turning cleanly inward to R = 0.454 m at Y = 3.54 m
            # (deeply sealed behind RadiatorMatrix + RadiatorBulkhead so zero sky gap is ever visible)
            for r_tgt, y_lip in (
                (0.458, NOSE_LIP_Y - 0.012),
                (0.454, NOSE_LIP_Y - 0.065),
                (0.454, NOSE_LIP_Y - 0.200),
            ):
                lip_ring = []
                for v_prev in prev_ring:
                    ang = math.atan2(v_prev.co.z, v_prev.co.x)
                    lip_ring.append(bm.verts.new((r_tgt * math.cos(ang), y_lip, r_tgt * math.sin(ang))))
                for i in range(n_ring):
                    j = (i + 1) % n_ring
                    try:
                        bm.faces.new((prev_ring[i], prev_ring[j], lip_ring[j], lip_ring[i]))
                    except ValueError:
                        pass
                prev_ring = lip_ring

    for f in bm.faces:
        f.smooth = True
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(raw.data)
    bm.free()
    raw.data.update()

    # Clear stale custom split normals before building sill skirts
    bpy.context.view_layer.objects.active = raw
    if raw.data.has_custom_normals:
        bpy.ops.mesh.customdata_custom_splitnormals_clear()

    # 5. Build clean cockpit SillSkirt + RearDeckBridge + CowlDeckBridge around untouched
    #    fw190-d9_cockpit.glb (CockpitStructure X=+-0.320, Y in [-0.770, +0.644])
    bvh_fus = make_bvh([raw])

    def flank_xz(side_s: float, y_q: float) -> tuple[float, float]:
        for z_probe in (0.4495, 0.446, 0.435, 0.420, 0.405, 0.390, 0.370):
            hit, _, _, _ = bvh_fus.ray_cast(Vector((side_s * 0.72, y_q, z_probe)), Vector((-side_s, 0.0, 0.0)), 0.50)
            if hit is not None and hit.x * side_s > 0.28:
                return hit.x, z_probe
        return side_s * 0.46, 0.425

    def glass_foot_x(y_q: float) -> float:
        # Half-width of the Canopy / CanopyHoodGlass lower edge (measured on the LOD0 glazing).
        ys, xs = (0.18, 0.30, 0.45, 0.55, 0.62), (0.305, 0.300, 0.288, 0.279, 0.271)
        return float(np.interp(y_q, ys, xs))

    skirt_parts: list[bpy.types.Object] = []
    for side in (-1.0, 1.0):
        rows: list[list[tuple[float, float, float]]] = [[] for _ in range(10)]
        # SillSkirt stays strictly outside CockpitStructure (|X| <= 0.320 at mid-cockpit, tapering forward)
        for k in range(45):
            yk = -0.72 + (0.62 - (-0.72)) * k / 44.0
            wk, _ = canopy_profile(min(max(yk, -0.57), 0.62))
            x_fl, z_fl = flank_xz(side, min(max(yk, -0.70), 0.60))
            x_outer = abs(x_fl)
            x_sill = max(0.308, min(wk + 0.015, 0.332)) if yk < 0.35 else max(0.240, wk + 0.012)
            # The sill follows the bottom edge of the glazing (same curve as canopy_sill_z in
            # build_fw190d9_cockpit.py); any higher and it walls in the lower canopy.
            if yk <= 0.18:
                z_sill = 0.490 - 0.038 * (yk + 1.11) / 1.29
            else:
                z_sill = 0.452 + 0.223 * min(1.0, (yk - 0.18) / 0.45) ** 1.25
            # The skin leaves the glass right at its lower edge and drops straight to the fuselage
            # shoulder. Taper the forward rim smoothly under the Jumo 213A cowl contour so no
            # square green shoulder corner stands proud outboard of the windscreen pillars.
            x_lip = max(x_sill + 0.004, glass_foot_x(yk) + 0.008)
            z_lip, z_out = z_sill - 0.004, z_fl
            w_cowl = smoothstep_scalar(0.42, 0.62, yk)
            hit_sill, _, _, _ = bvh_fus.ray_cast(Vector((side * x_sill, 0.625, 1.2)), Vector((0.0, 0.0, -1.0)), 1.0)
            if hit_sill is not None and z_sill > hit_sill.z - 0.002:
                z_sill = z_sill + w_cowl * ((hit_sill.z - 0.002) - z_sill)
            hit_lip, _, _, _ = bvh_fus.ray_cast(Vector((side * x_lip, 0.625, 1.2)), Vector((0.0, 0.0, -1.0)), 1.0)
            if hit_lip is not None and z_lip > hit_lip.z - 0.003:
                z_lip = z_lip + w_cowl * ((hit_lip.z - 0.003) - z_lip)
            rows[0].append((side * x_sill, yk, z_sill))
            for r in range(1, len(rows)):
                t = (r - 1) / (len(rows) - 2)
                x, z = x_lip + (x_outer - x_lip) * t, z_lip + (z_out - z_lip) * t
                # Bulge forward to meet the convex cowl, or its open rim shows behind the slope.
                hit, _, _, _ = bvh_fus.ray_cast(Vector((side * x, 0.625, 1.2)), Vector((0.0, 0.0, -1.0)), 1.0)
                if hit is not None and 0.0 < t < 1.0:
                    z += w_cowl * max(0.0, min(hit.z - 0.001, z_lip) - z)
                rows[r].append((side * x, yk, z))
        sv = [p for row in rows for p in row]
        nk = len(rows[0])
        sf = []
        for r in range(len(rows) - 1):
            for k in range(nk - 1):
                q = (r * nk + k, (r + 1) * nk + k, (r + 1) * nk + k + 1, r * nk + k + 1)
                sf.append(q if side > 0 else q[::-1])
        sk_obj = mesh_object(f"SillSkirt_{side:+.0f}", sv, sf, exterior, mats["airframe"], smooth=True, split_angle_deg=180.0)
        sk_obj.modifiers.clear()
        # Ensure SillSkirt exterior faces strictly point OUTWARD (+side X / +Z) and solidify
        # by 4 mm downward/inward into the fuselage shell so it forms a closed positive-volume
        # sheet-metal coaming lip (zero open inward-shell artifacts, zero cockpit intrusion!).
        bm_sk = bmesh.new()
        bm_sk.from_mesh(sk_obj.data)
        bmesh.ops.recalc_face_normals(bm_sk, faces=bm_sk.faces)
        out_score = sum(f.normal.x * side + f.normal.z * 0.5 for f in bm_sk.faces)
        if out_score < 0.0:
            bmesh.ops.reverse_faces(bm_sk, faces=bm_sk.faces)
        bm_sk.to_mesh(sk_obj.data)
        bm_sk.free()
        sk_obj.data.update()

        bpy.ops.object.select_all(action="DESELECT")
        sk_obj.select_set(True)
        bpy.context.view_layer.objects.active = sk_obj
        sol = sk_obj.modifiers.new("SillThickness", "SOLIDIFY")
        sol.thickness = 0.004
        sol.offset = -1.0  # extrudes inward/downward along -normal, leaving outer skin bit-identical!
        bpy.ops.object.modifier_apply(modifier=sol.name)

        bm_sk2 = bmesh.new()
        bm_sk2.from_mesh(sk_obj.data)
        _ensure_outward_solid(bm_sk2)
        bm_sk2.to_mesh(sk_obj.data)
        bm_sk2.free()
        sk_obj.data.update()

        es_sk = sk_obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        es_sk.use_edge_angle = True
        es_sk.split_angle = math.radians(32.0)
        es_sk.use_edge_sharp = False
        bpy.ops.object.modifier_apply(modifier=es_sk.name)
        skirt_parts.append(sk_obj)

    # Rear spine turtledeck bridge behind CockpitStructure (Y in [-0.82, -0.70])
    rear_rings = []
    for k in range(4):
        yk = -0.71 - 0.09 * (k / 3.0)
        xl, zl = flank_xz(-1.0, max(yk, -0.71))
        xr, zr = flank_xz(1.0, max(yk, -0.71))
        ring = []
        for j in range(13):
            u = -1.0 + 2.0 * j / 12.0
            x_j = xl + (xr - xl) * (j / 12.0)
            z_edge = (zl if u < 0 else zr) - 0.002
            z_nom = z_edge + (0.675 - z_edge) * ((1.0 - u * u) ** 0.72)
            ring.append((x_j, yk, z_nom))
        rear_rings.append(ring)
    r_verts = [v for r in rear_rings for v in r]
    r_faces = [
        (i * 13 + j, (i + 1) * 13 + j, (i + 1) * 13 + j + 1, i * 13 + j + 1)
        for i in range(len(rear_rings) - 1)
        for j in range(12)
    ]
    rb_obj = mesh_object("RearDeckBridge", r_verts, r_faces, exterior, mats["airframe"], smooth=True, split_angle_deg=45.0)
    bpy.context.view_layer.objects.active = rb_obj
    bpy.ops.object.modifier_apply(modifier="EdgeSplit")
    skirt_parts.append(rb_obj)

    # Forward coaming bridge ahead of windscreen (Y in [0.60, 0.68])
    front_rings = []
    for k in range(3):
        yk = 0.60 + 0.04 * k
        xl, zl = flank_xz(-1.0, min(yk, 0.61))
        xr, zr = flank_xz(1.0, min(yk, 0.61))
        ring = []
        for j in range(11):
            u = -1.0 + 2.0 * j / 10.0
            x_j = xl + (xr - xl) * (j / 10.0)
            z_edge = (zl if u < 0 else zr) - 0.002
            z_nom = z_edge + (0.675 - z_edge) * ((1.0 - u * u) ** 0.72)
            ring.append((x_j, yk, z_nom))
        front_rings.append(ring)
    f_verts = [v for r in front_rings for v in r]
    f_faces = [
        (i * 11 + j, i * 11 + j + 1, (i + 1) * 11 + j + 1, (i + 1) * 11 + j)
        for i in range(len(front_rings) - 1)
        for j in range(10)
    ]
    cb_obj = mesh_object("CowlDeckBridge", f_verts, f_faces, exterior, mats["airframe"], smooth=True, split_angle_deg=45.0)
    bpy.context.view_layer.objects.active = cb_obj
    bpy.ops.object.modifier_apply(modifier="EdgeSplit")
    skirt_parts.append(cb_obj)

    # Join fuselage + sill bridges, then slice seamlessly into Front / Center / Rear
    raw = join_meshes("FuselageIntact", [raw] + skirt_parts, exterior)
    set_part_tag(raw, 0)

    def _cut_piece(name: str, keep_fn) -> bpy.types.Object:
        copy = raw.copy()
        copy.data = raw.data.copy()
        copy.name = name
        copy.data.name = name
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

        seam_vg = copy.vertex_groups.new(name="CutSeam")
        seam_idx = [
            v.index for v in copy.data.vertices
            if abs(v.co.y - FUSELAGE_CUT_FRONT_Y) < 0.20 or abs(v.co.y - FUSELAGE_CUT_REAR_Y) < 0.20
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

    if aft_spine_isls:
        spine_obj = fw8.make_mesh_from_islands(
            "AftCanopySpine", aft_spine_isls, exterior, mats["airframe"],
            decimate_ratio=0.45, split_angle_deg=38.0,
        )
        # Taper AftCanopySpine smoothly down into the lowered FuselageRear spine (0 mm at canopy
        # rear bow y=-1.10 for a watertight hood seam, -5.5 cm by y=-1.85 -> removes the 6 cm cliff).
        bm_sp = bmesh.new()
        bm_sp.from_mesh(spine_obj.data)
        for v in bm_sp.verts:
            if v.co.y < -1.10 and v.co.z > 0.34:
                wy_sp = smoothstep_scalar(1.10, 1.85, -v.co.y)
                wz_sp = smoothstep_scalar(0.34, 0.50, v.co.z)
                v.co.z -= 0.055 * wy_sp * wz_sp
        bmesh.ops.recalc_face_normals(bm_sp, faces=bm_sp.faces)
        bm_sp.to_mesh(spine_obj.data)
        bm_sp.free()
        spine_obj.data.update()
        set_part_tag(spine_obj, 0)
        f_rear = join_meshes("FuselageRear", [f_rear, spine_obj], exterior)

    return f_front, f_center, f_rear


# ---------------------------------------------------------------------------
# Enlarged D-9 Vertical Fin & Broad-Chord Rudder (overall length 10.20 m)
# ---------------------------------------------------------------------------


def build_d9_fin_and_rudder(
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[bpy.types.Object, bpy.types.Object]:
    """Build the crisp, authentic Fw 190 D-9 vertical fin and rudder directly from the
    Huber 3-view (straight swept leading edge, flat horizontal fin crown + aerial horn,
    straight gently forward-raked rudder trailing edge, rounded bottom heel; length 10.200 m)."""
    hinge_y = RUDDER_HINGE_Y  # -5.295 m exact vertical rudder post
    top_z = 1.475

    # Exact Huber Fw 190 D-9 side-view profile: (z, leading_edge_y, trailing_edge_y)
    # Straight diagonal fin LE from dorsal fillet (z=0.58 -> z=1.36), crisp tight shoulder
    # into flat horizontal fin top (z=1.475), smooth upper rudder corner into straight
    # forward-raked trailing edge (z=1.18..0.25), and classic Fw 190 curved bottom heel
    # reaching Y = -5.850 m -> overall length 4.350 - (-5.850) = 10.200 m exact.
    profile = [
        (-0.148, -4.78, -5.355),
        (-0.105, -4.60, -5.505),
        (-0.020, -4.38, -5.665),
        (0.080, -4.18, -5.770),
        (0.200, -3.98, -5.838),
        (0.270, -3.86, -5.850),
        (0.400, -3.94, -5.835),
        (0.480, -4.09, -5.822),
        (0.560, -4.19, -5.810),
        (0.640, -4.26, -5.794),
        (0.800, -4.38, -5.756),
        (1.000, -4.53, -5.708),
        (1.180, -4.66, -5.664),
        (1.280, -4.74, -5.615),
        (1.360, -4.80, -5.545),
        (1.415, -4.86, -5.465),
        (1.452, -4.93, -5.385),
        (1.472, -5.01, -5.325),
        (1.475, -5.12, -5.298),
    ]

    hinge_z = 0.68
    fin_rings = []
    rudder_rings = []
    for z, le_y, te_y in profile:
        chord = max(0.08, le_y - te_y)
        local_hinge = max(te_y + 0.002, min(le_y - 0.03, hinge_y))
        hinge_frac = (le_y - local_hinge) / chord
        thickness = 0.095 - 0.035 * max(0.0, min(1.0, (z - 0.35) / (top_z - 0.35)))

        def half(c: float) -> float:
            return naca_offset(0.0, 0.4, thickness, c)[1]

        def pt(c: float, sign: float) -> tuple[float, float, float]:
            return (sign * half(c) * chord, le_y - c * chord, z)

        fin_cs = [hinge_frac * 0.5 * (1.0 - math.cos(math.pi * i / 12.0)) for i in range(13)]
        rud_cs = [hinge_frac + (1.0 - hinge_frac) * i / 10.0 for i in range(11)]

        fin_rings.append([pt(c, 1.0) for c in fin_cs] + [pt(c, -1.0) for c in reversed(fin_cs[1:])])
        rudder_rings.append([
            (p[0], p[1] - hinge_y, p[2] - hinge_z)
            for p in ([pt(c, 1.0) for c in rud_cs] + [pt(c, -1.0) for c in reversed(rud_cs[:-1])])
        ])

    fin_body = loft("FinBody", fin_rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=32.0)
    # Small distinctive Fw 190 D-9 triangular fin-tip aerial horn sitting on the flat fin top
    horn_rings = []
    for z_h, y_le_h, y_te_h, hw_h in (
        (1.465, -4.960, -5.085, 0.018),
        (1.510, -4.990, -5.068, 0.014),
        (1.560, -5.012, -5.052, 0.009),
        (1.595, -5.022, -5.042, 0.005),
    ):
        yc_h = 0.5 * (y_le_h + y_te_h)
        hl_h = 0.5 * (y_le_h - y_te_h)
        horn_rings.append([
            (hw_h * math.sin(math.tau * k / 12.0), yc_h + hl_h * math.cos(math.tau * k / 12.0), z_h)
            for k in range(12)
        ])
    fin_horn = loft("FinAerialHorn", horn_rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=35.0)
    fin_obj = join_meshes("Fin", [fin_body, fin_horn], exterior)
    set_part_tag(fin_obj, 7)

    rud_pivot = Vector((0.0, hinge_y, hinge_z))
    rud_empty = empty("Rudder", rud_pivot, exterior)
    rud_surf = loft("RudderSurface", rudder_rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=32.0)
    rud_surf.location = rud_pivot
    set_part_tag(rud_surf, 2)

    # Flush recessed Flettner trim-tab relief along the straight raked rudder TE (no protruding step)
    trim_tab = box("RudderTrimTab", (0.0, -5.772, 0.56), (0.007, 0.052, 0.30), exterior, mats["airframe"],
                   rotation=(math.radians(13.5), 0.0, 0.0))
    set_part_tag(trim_tab, 2)
    rud_body = join_meshes("RudderBody", [rud_surf, trim_tab], exterior)
    repivot_and_parent(rud_body, rud_pivot, rud_empty)

    tail_nav = cylinder("NavLightTail", (0.0, -5.846, 0.27), 0.014, 0.024, exterior, mats["tail_lens"],
                        axis=(0.0, 1.0, 0.0), vertices=10)
    repivot_and_parent(tail_nav, rud_pivot, rud_empty)

    return fin_obj, rud_empty


# ---------------------------------------------------------------------------
# Jumo 213A Annular Radiator, 12 Cooling Gills, 6+6 Exhausts, Supercharger, Guns
# ---------------------------------------------------------------------------


def build_jumo_cowl_and_details(
    fuselage_front: bpy.types.Object,
    wing_obj: bpy.types.Object,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[list[bpy.types.Object], list[bpy.types.Object]]:
    """Build Jumo 213A annular radiator (R=0.562 m), 12 cooling flaps around full 360 deg,
    6+6 recessed exhausts + front blister, bold starboard supercharger intake scoop,
    MG 131 & MG 151/20 barrels, and blown-canopy aerial wire (no fake dorsal mast)."""
    af_parts: list[bpy.types.Object] = []
    hw_parts: list[bpy.types.Object] = []
    bvh_cowl = make_bvh([fuselage_front])
    bvh_w = make_bvh([wing_obj])

    # 1. Sealed recessed annular radiator cavity:
    #    - Solid dark bulkhead disc behind the radiator core (R=0.538 m at Y=3.53..3.57) completely sealing the nose
    #      against any sky see-through from low front-underside camera angles
    #    - Annular radiator core (R=0.285..0.464 at Y=3.59), 12 radial guide vanes, 4 concentric shutter rings,
    #      and top 12 o'clock oil-cooler fairing block (matching Huber front view)
    matrix_y = 3.59
    hw_parts.append(cylinder("RadiatorBulkhead", (0.0, 3.545, THRUST_Z), 0.538, 0.055, exterior, mats["cockpit_dark"],
                             axis=(0.0, 1.0, 0.0), vertices=36))
    inner_r, outer_r = 0.285, 0.464
    rad_verts, rad_faces = [], []
    n_seg = 44
    for r in (inner_r, outer_r):
        for i in range(n_seg):
            a = math.tau * i / n_seg
            rad_verts.append((r * math.cos(a), matrix_y, THRUST_Z + r * math.sin(a)))
    for i in range(n_seg):
        j = (i + 1) % n_seg
        rad_faces.append((i, j, n_seg + j, n_seg + i))
    hw_parts.append(mesh_object("RadiatorMatrix", rad_verts, rad_faces, exterior, mats["rad_core"], smooth=False))

    # 12 radial intake guide vanes + 4 concentric circular radiator shutter rings
    for i in range(12):
        a = math.tau * i / 12.0
        hw_parts.append(box(
            f"RadiatorVane_{i}",
            (0.376 * math.cos(a), matrix_y + 0.042, THRUST_Z + 0.376 * math.sin(a)),
            (0.168, 0.036, 0.008),
            exterior,
            mats["gun_metal"],
            rotation=(0.0, a + math.pi * 0.5, 0.0),
        ))
    for r_ring in (0.330, 0.365, 0.400, 0.434):
        ring_pts = [
            (r_ring * math.cos(math.tau * k / 32), matrix_y + 0.048, THRUST_Z + r_ring * math.sin(math.tau * k / 32))
            for k in range(33)
        ]
        hw_parts.append(tube_from_points(f"RadiatorRing_{r_ring:.3f}", ring_pts, 0.0055, exterior, mats["gun_metal"], resolution=0))

    # Top 12 o'clock oil-cooler divider fairing visible in the Huber front view
    oil_div = box("RadiatorTopFairing", (0.0, matrix_y + 0.055, THRUST_Z + 0.382), (0.068, 0.100, 0.168), exterior, mats["airframe"])
    set_part_tag(oil_div, 0)
    af_parts.append(oil_div)

    # Solid inner spinner shroud & nose-cone collar bridging cleanly from bulkhead (Y=3.53) to spinner backplate (Y=3.75)
    shroud_rings = []
    for y_s, r_s in ((3.53, 0.292), (3.64, 0.298), (3.75, 0.305)):
        shroud_rings.append([(r_s * math.cos(math.tau * k / 28), y_s, THRUST_Z + r_s * math.sin(math.tau * k / 28)) for k in range(28)])
    hw_parts.append(loft("SpinnerShroud", shroud_rings, exterior, mats["cockpit_dark"], cap_start=True, cap_end=True, split_angle_deg=45.0))

    # 2. 12 curved hinged annular radiator cooling flaps around full 360 deg (Y = 3.13..3.34, R = 0.562..0.570)
    for i in range(12):
        a_mid = math.tau * (i + 0.5) / 12.0
        da = math.tau / 12.0 * 0.465
        gill_rings = []
        for y_g, r_g in ((3.345, 0.562), (3.240, 0.567), (3.130, 0.571)):
            ring = []
            for s in range(5):
                ak = a_mid - da + (2.0 * da) * (s / 4.0)
                ring.append((r_g * math.cos(ak), y_g, THRUST_Z + r_g * math.sin(ak)))
            for s in range(4, -1, -1):
                ak = a_mid - da + (2.0 * da) * (s / 4.0)
                ring.append(((r_g - 0.011) * math.cos(ak), y_g, THRUST_Z + (r_g - 0.011) * math.sin(ak)))
            gill_rings.append(ring)
        gill = loft(f"CowlGill_{i}", gill_rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=35.0)
        set_part_tag(gill, 0)
        af_parts.append(gill)

    # 3. 6 + 6 Jumo 213A side exhaust stubs in recessed fairing troughs (Y = 1.84..2.83, Z = -0.180)
    #    plus the characteristic streamlined forward fairing blister (Y = 2.85..3.02) per Huber side/top views
    for side, sfx in ((-1.0, "L"), (1.0, "R")):
        slot_y = 2.34
        slot_z = -0.180
        hit_s, _, _, _ = bvh_cowl.ray_cast(Vector((side * 0.95, slot_y, slot_z)), Vector((-side, 0.0, 0.0)), 0.85)
        sx_wall = hit_s.x if hit_s is not None else side * 0.575
        hw_parts.append(box(f"ExhaustTrough_{sfx}", (sx_wall - side * 0.014, slot_y, slot_z),
                            (0.044, 1.06, 0.112), exterior, mats["exhaust_bore"]))

        # Streamlined aerodynamic blister immediately ahead of stack #1 (Y = 2.85..3.02)
        blis_rings = []
        for f, bw, bh in ((0.0, 0.010, 0.014), (0.25, 0.042, 0.044), (0.65, 0.056, 0.052), (1.0, 0.054, 0.050)):
            yb = 3.02 - 0.17 * f
            hit_b, _, _, _ = bvh_cowl.ray_cast(Vector((side * 0.95, yb, slot_z)), Vector((-side, 0.0, 0.0)), 0.85)
            bx = (hit_b.x - side * 0.014) if hit_b is not None else sx_wall
            ring = []
            for k in range(14):
                a = math.tau * k / 14.0
                px = bx + side * max(-0.015, bw * math.cos(a))
                pz = slot_z + bh * math.sin(a)
                ring.append((px, yb, pz))
            blis_rings.append(ring)
        blister_obj = loft(f"ExhaustBlister_{sfx}", blis_rings, exterior, mats["airframe"],
                           cap_start=True, cap_end=True, split_angle_deg=38.0)
        set_part_tag(blister_obj, 0)
        af_parts.append(blister_obj)

        for i in range(6):
            sy = 2.83 - i * 0.194
            hit_e, _, _, _ = bvh_cowl.ray_cast(Vector((side * 0.95, sy, slot_z)), Vector((-side, 0.0, 0.0)), 0.85)
            bx = hit_e.x - side * 0.012 if hit_e is not None else sx_wall
            base = (bx, sy, slot_z)
            tip = (bx + side * 0.072, sy - 0.115, slot_z - 0.020)
            hw_parts.append(tapered_tube(f"ExhaustStub_{sfx}_{i}", base, tip, 0.032, 0.040,
                                         exterior, mats["hot_steel"], segments=12))
            hw_parts.append(cylinder(f"ExhaustBore_{sfx}_{i}", tip, 0.025, 0.018, exterior, mats["exhaust_bore"],
                                     axis=(side * 0.48, -0.86, -0.15), vertices=10))

    # 4. Starboard Jumo 213A Supercharger Intake Scoop (X > 0, exact Huber top + front coordinates:
    #    lip at Y=2.35, sleek streamlined teardrop merging flush into cowl at Y=1.65, Z=+0.185, X_max=+0.735)
    scoop_rings = []
    for y_s, rw, rh, x_ctr_off in (
        (2.35, 0.088, 0.088, 0.068),
        (2.26, 0.092, 0.090, 0.074),
        (2.12, 0.088, 0.086, 0.064),
        (1.94, 0.070, 0.072, 0.034),
        (1.78, 0.044, 0.048, 0.004),
        (1.65, 0.018, 0.022, -0.020),
    ):
        hit_sc, _, _, _ = bvh_cowl.ray_cast(Vector((1.05, y_s, 0.185)), Vector((-1.0, 0.0, 0.0)), 0.95)
        cx_wall = (hit_sc.x - 0.012) if hit_sc is not None else 0.58
        cx = cx_wall + x_ctr_off
        ring = []
        for k in range(20):
            a = math.tau * k / 20.0
            px = max(cx_wall - 0.035, cx + rw * math.cos(a))
            pz = 0.185 + rh * math.sin(a)
            ring.append((px, y_s, pz))
        scoop_rings.append(ring)
    scoop_obj = loft("SuperchargerScoop", scoop_rings, exterior, mats["airframe"],
                     cap_start=False, cap_end=True, split_angle_deg=38.0)
    set_part_tag(scoop_obj, 0)
    af_parts.append(scoop_obj)
    # Sealed dark supercharger intake bore at Y = 2.35, Z = +0.185
    hit_m, _, _, _ = bvh_cowl.ray_cast(Vector((1.05, 2.35, 0.185)), Vector((-1.0, 0.0, 0.0)), 0.95)
    mx = ((hit_m.x - 0.012) if hit_m is not None else 0.58) + 0.068
    hw_parts.append(cylinder("SuperchargerMouth", (mx, 2.332, 0.185), 0.076, 0.06, exterior, mats["exhaust_bore"],
                             axis=(0.0, 1.0, 0.0), vertices=18))

    # 5. Twin synchronised 13 mm MG 131 nose gun muzzles peeking cleanly out of breech cover ports
    #    into the shallow upper cowl blast troughs (per Huber side & top views)
    for side, sfx in ((-1.0, "L"), (1.0, "R")):
        gx = side * 0.155
        hw_parts.append(tapered_tube(f"MG131Barrel_{sfx}", (gx, 1.70, 0.596), (gx, 1.94, 0.590),
                                     0.019, 0.014, exterior, mats["gun_metal"], segments=10))
        hw_parts.append(cylinder(f"MG131Muzzle_{sfx}", (gx, 1.944, 0.590), 0.008, 0.012,
                                 exterior, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=8))

    # 6. Flush wing-root 20 mm MG 151/20 cannon barrels + muzzles (|X| = 1.08 m, muzzle Y = 1.96 m)
    for side, sfx in ((-1.0, "L"), (1.0, "R")):
        cx = side * 1.08
        le_y = 1.84
        zlo, zhi = _wing_surface_z(bvh_w, cx, le_y - 0.10)
        zc = 0.5 * (zlo + zhi) - 0.01
        hw_parts.append(tapered_tube(f"WingCannonShroud_{sfx}", (cx, le_y - 0.08, zc), (cx, le_y + 0.06, zc),
                                     0.036, 0.022, exterior, mats["gun_metal"], segments=12))
        hw_parts.append(tapered_tube(f"WingCannonBarrel_{sfx}", (cx, le_y + 0.04, zc), (cx, 1.96, zc),
                                     0.018, 0.015, exterior, mats["gun_metal"], segments=10))
        hw_parts.append(cylinder(f"WingCannonMuzzle_{sfx}", (cx, 1.962, zc), 0.009, 0.010,
                                 exterior, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=8))

    # 7. Authentic blown Galland-canopy radio aerial wire (runs directly from blown hood crown to
    #    fin-tip horn with thin vertical lead-in wire — NO fake dorsal mast behind the canopy!)
    #    plus ventral FuG 25a whip + Morane whip.
    hw_parts.append(cylinder_between("AntennaWire", (0.0, -0.05, 1.012), (0.0, -5.03, 1.590),
                                     0.0028, exterior, mats["dark"], vertices=6))
    hw_parts.append(cylinder_between("AntennaLeadIn", (0.0, -3.18, 1.375), (0.0, -3.10, 0.425),
                                     0.0024, exterior, mats["dark"], vertices=6))
    hw_parts.append(tapered_tube("FuG25aAerial", (0.0, -2.84, -0.39), (0.0, -2.87, -0.71),
                                 0.010, 0.003, exterior, mats["dark"], segments=8))
    hw_parts.append(cylinder_between("MoraneWhip", (-2.42, 0.56, -0.25), (-2.42, 0.36, -0.49),
                                     0.005, exterior, mats["dark"], vertices=8))

    return af_parts, hw_parts


# ---------------------------------------------------------------------------
# Blunt-Ogive Spinner (part_tag=3) & 3.50 m Wide-Blade VS 111 Propeller
# ---------------------------------------------------------------------------


SPINNER_PROFILE = [
    (0.004, 0.022),
    (0.050, 0.140),
    (0.120, 0.202),
    (0.200, 0.246),
    (0.300, 0.278),
    (0.420, 0.298),
    (0.540, 0.307),
    (0.620, 0.310),
]


def _spinner_radius(s: float) -> float:
    for (s0, r0), (s1, r1) in zip(SPINNER_PROFILE, SPINNER_PROFILE[1:]):
        if s0 <= s <= s1:
            return r0 + (r1 - r0) * (s - s0) / (s1 - s0)
    return SPINNER_PROFILE[-1][1]


def build_d9_propeller_and_spinner(
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[bpy.types.Object, list[bpy.types.Object]]:
    """Build authentic blunt-ogive D-9 spinner (Y=3.73..4.35 m, R=0.310 m, painted via airframe)
    and 3-blade 3.50 m Junkers VS 111 wooden paddle propeller at PROP_Y = 3.85 m."""
    rings = []
    for i in range(14):
        f = i / 13.0
        sta = SPINNER_BACK_S * (1.0 - f) ** 1.15 + 0.004
        y = _y(sta)
        r = max(0.010, _spinner_radius(sta)) if i < 13 else 0.010
        rings.append([(r * math.cos(math.tau * k / 32.0), y, THRUST_Z + r * math.sin(math.tau * k / 32.0)) for k in range(32)])
    spinner_obj = loft("SpinnerCone", rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=45.0)
    set_part_tag(spinner_obj, 3)

    sp_hw = [
        cylinder("SpinnerBack", (0.0, _y(SPINNER_BACK_S + 0.010), THRUST_Z), 0.304, 0.032, exterior, mats["dark"],
                 axis=(0.0, 1.0, 0.0), vertices=32),
    ]

    # 3.50 m Junkers VS 111 wooden paddle propeller (PROP_Y = 3.85 m, radius = 1.75 m)
    prop_pivot = Vector((0.0, PROP_Y, THRUST_Z))
    prop_empty = empty("Propeller", prop_pivot, exterior)

    stations = [0.27, 0.45, 0.72, 1.02, 1.32, 1.56, 1.70, 1.75]
    chords = [0.24, 0.36, 0.43, 0.44, 0.40, 0.31, 0.19, 0.08]
    for b_idx in range(3):
        angle = math.tau * b_idx / 3.0
        ca, sa = math.cos(angle), math.sin(angle)
        verts, faces = [], []
        ring_indices = []
        for r, chord in zip(stations, chords):
            pitch = math.radians(48.0 - 25.0 * (r - 0.27) / 1.48)
            section = airfoil_loop(0.04, 0.4, 0.13, count=14)
            start = len(verts)
            for cx, cz in section:
                z_local = (cx - 0.36) * chord
                y_local = cz * chord
                y_rot = y_local * math.cos(pitch) - z_local * math.sin(pitch)
                z_rot = y_local * math.sin(pitch) + z_local * math.cos(pitch)
                verts.append((r * ca - z_rot * sa, y_rot, r * sa + z_rot * ca))
            ring_indices.append((start, len(section)))
        for i in range(len(ring_indices) - 1):
            s0, n = ring_indices[i]
            s1, _ = ring_indices[i + 1]
            for j in range(n):
                j2 = (j + 1) % n
                faces.append((s0 + j, s0 + j2, s1 + j2, s1 + j))
        s0, n = ring_indices[0]
        faces.append(tuple(range(s0 + n - 1, s0 - 1, -1)))
        s1, n = ring_indices[-1]
        faces.append(tuple(range(s1, s1 + n)))

        blade = mesh_object(f"PropBlade{b_idx}", verts, faces, exterior, mats["prop_blade"],
                            smooth=True, split_angle_deg=38.0)
        blade.location = prop_pivot
        parent_keep(blade, prop_empty)

    root = cylinder("PropellerRoot", prop_pivot, 0.18, 0.18, exterior, mats["dark"],
                    axis=(0.0, 1.0, 0.0), vertices=20)
    repivot_and_parent(root, prop_pivot, prop_empty)

    return spinner_obj, sp_hw


# ---------------------------------------------------------------------------
# Recessed RLM 02 Wheel Wells & Articulated D-9 Undercarriage (Z_min = -2.17 m)
# ---------------------------------------------------------------------------


def _build_d9_keyhole_loop_2d(sign: float) -> list[tuple[float, float]]:
    """Return a clean CCW 2D polygon for the Fw 190 D-9 inward-retracting main wheel bay
    (circular bay at (sign*0.98, 1.32) r=0.335 + leg trough to trunnion (sign*1.985, 1.48)),
    strictly inside the D-9 wing leading/trailing edges."""
    cx, cy, rad = sign * 0.98, 1.32, 0.335
    tx, ty = sign * 1.985, 1.48
    hw = 0.090
    dux, duy = tx - cx, ty - cy
    dist = math.hypot(dux, duy)
    ux, uy = dux / dist, duy / dist
    base_ang = math.atan2(uy, ux)
    d_ang = math.asin(hw / rad)

    pts: list[tuple[float, float]] = []
    n_arc = 28
    a_start = base_ang + d_ang
    a_end = base_ang + math.tau - d_ang
    for i in range(n_arc + 1):
        a = a_start + (a_end - a_start) * (i / n_arc)
        pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
    n_cap = 8
    for i in range(n_cap + 1):
        a = base_ang - math.pi * 0.5 + math.pi * (i / n_cap)
        pts.append((tx + hw * math.cos(a), ty + hw * math.sin(a)))
    return pts


def _ensure_outward_solid(bm: bmesh.types.BMesh) -> None:
    if not bm.faces:
        return
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    ctr = sum((v.co for v in bm.verts), Vector((0.0, 0.0, 0.0))) / max(1, len(bm.verts))
    svol = 0.0
    for f in bm.faces:
        vs = [v.co - ctr for v in f.verts]
        for k in range(1, len(vs) - 1):
            svol += vs[0].dot(vs[k].cross(vs[k + 1])) / 6.0
    if svol < 0.0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)


def carve_and_build_d9_wheel_wells(
    wing_obj: bpy.types.Object, mats: dict[str, bpy.types.Material], exterior: bpy.types.Collection
) -> list[bpy.types.Object]:
    """Carve smooth recessed RLM 02 keyhole main wheel bays into the shifted D-9 lower wing
    via exact boolean cutting and construct flush liners, rims, ribs, jacks, and hydraulic lines."""
    wing_obj.data.calc_loop_triangles()
    w_verts = [wing_obj.matrix_world @ v.co for v in wing_obj.data.vertices]
    w_tris = [tuple(t.vertices) for t in wing_obj.data.loop_triangles]
    bvh = BVHTree.FromPolygons(w_verts, w_tris, all_triangles=True)

    well_parts: list[bpy.types.Object] = []
    cut_marker_mat = bpy.data.materials.new("__D9WellCutMarker")
    wing_obj.data.materials.append(cut_marker_mat)
    cut_mat_idx = list(wing_obj.data.materials).index(cut_marker_mat)

    cy_bay = 1.32  # strictly >= 13 cm aft of shifted wing leading edge (~1.795 m at |X|=0.98)

    for sign, sfx in ((-1.0, "L"), (1.0, "R")):
        loop_2d = _build_d9_keyhole_loop_2d(sign)
        n_pts = len(loop_2d)

        # 1. Exact closed keyhole boolean cutter cutting ONLY the lower wing skin.
        cut_bot = [(px, py, -1.25) for px, py in loop_2d]
        cut_top = []
        for px, py in loop_2d:
            zlo, zhi = _wing_surface_z(bvh, px, py)
            cut_top.append((px, py, 0.5 * (zlo + zhi) - 0.015))
        c_verts = cut_bot + cut_top
        c_faces = [
            (i, (i + 1) % n_pts, n_pts + ((i + 1) % n_pts), n_pts + i)
            for i in range(n_pts)
        ] + [tuple(reversed(range(n_pts))), tuple(range(n_pts, 2 * n_pts))]
        cutter = mesh_object(f"WheelWellCutter_{sfx}", c_verts, c_faces, exterior, cut_marker_mat, smooth=False)
        bm_c = bmesh.new()
        bm_c.from_mesh(cutter.data)
        _ensure_outward_solid(bm_c)
        bm_c.to_mesh(cutter.data)
        bm_c.free()

        bpy.ops.object.select_all(action="DESELECT")
        wing_obj.select_set(True)
        bpy.context.view_layer.objects.active = wing_obj
        b_mod = wing_obj.modifiers.new(f"CutD9Well_{sfx}", "BOOLEAN")
        b_mod.operation = "DIFFERENCE"
        b_mod.solver = "EXACT"
        b_mod.object = cutter
        bpy.ops.object.modifier_apply(modifier=b_mod.name)
        bpy.data.objects.remove(cutter, do_unlink=True)

        # 2. Recessed RLM 02 wheel well liner + flush rim lip following exact wing contour.
        cx, cy, rad = sign * 0.98, cy_bay, 0.335
        liner_verts, liner_faces, rim_verts, rim_faces, roof_ring = [], [], [], [], []
        rim_w = 0.024
        for i, (px, py) in enumerate(loop_2d):
            zlo, zhi = _wing_surface_z(bvh, px, py)
            z_bot = zlo + 0.001
            z_top = min(zhi - 0.055, zlo + 0.145)
            liner_verts.append((px, py, z_bot))
            liner_verts.append((px, py, z_top))
            roof_ring.append((px, py, z_top))

            p_prev = loop_2d[(i - 1) % n_pts]
            p_next = loop_2d[(i + 1) % n_pts]
            tx_e, ty_e = p_next[0] - p_prev[0], p_next[1] - p_prev[1]
            tlen = max(1e-6, math.hypot(tx_e, ty_e))
            nx_e, ny_e = ty_e / tlen, -tx_e / tlen
            px_o, py_o = px + nx_e * rim_w, py + ny_e * rim_w
            zlo_o, _ = _wing_surface_z(bvh, px_o, py_o)
            rim_verts.append((px, py, zlo - 0.001))
            rim_verts.append((px_o, py_o, zlo_o - 0.001))

        for i in range(n_pts):
            ni = (i + 1) % n_pts
            liner_faces.append((2 * i, 2 * i + 1, 2 * ni + 1, 2 * ni))
            rim_faces.append((2 * i, 2 * ni, 2 * ni + 1, 2 * i + 1))

        roof_bm = bmesh.new()
        r_bvs = [roof_bm.verts.new(co) for co in roof_ring]
        try:
            rf = roof_bm.faces.new(list(reversed(r_bvs)))
            bmesh.ops.triangulate(roof_bm, faces=[rf])
            bmesh.ops.recalc_face_normals(roof_bm, faces=roof_bm.faces)
            for f in roof_bm.faces:
                if f.normal.z > 0.0:
                    f.normal_flip()
            roof_base = len(liner_verts)
            for v in roof_bm.verts:
                liner_verts.append((v.co.x, v.co.y, v.co.z))
            for f in roof_bm.faces:
                liner_faces.append(tuple(roof_base + v.index for v in f.verts))
        finally:
            roof_bm.free()

        well_parts.append(mesh_object(f"WheelWellLiner_{sfx}", liner_verts, liner_faces, exterior, mats["wheel_well"], smooth=False))
        well_parts.append(mesh_object(f"WheelWellRim_{sfx}", rim_verts, rim_faces, exterior, mats["wheel_well_rib"], smooth=False))

        for rx_off in (-0.14, 0.0, 0.14):
            rx = cx + sign * rx_off
            half_chord_rib = math.sqrt(max(0.01, (rad - 0.04) ** 2 - rx_off * rx_off))
            zlo_r, zhi_r = _wing_surface_z(bvh, rx, cy)
            z_roof = min(zhi_r - 0.060, zlo_r + 0.140)
            well_parts.append(box(f"WellRib_{sfx}_{rx_off:+.2f}", (rx, cy, z_roof - 0.014),
                                  (0.012, half_chord_rib * 1.70, 0.024), exterior, mats["wheel_well_rib"]))

        j_a = (sign * 1.32, cy_bay + 0.05, _wing_surface_z(bvh, sign * 1.32, cy_bay + 0.05)[0] + 0.085)
        j_mid = (sign * 1.66, cy_bay + 0.11, _wing_surface_z(bvh, sign * 1.66, cy_bay + 0.11)[0] + 0.078)
        j_b = (sign * 1.96, cy_bay + 0.16, _wing_surface_z(bvh, sign * 1.96, cy_bay + 0.16)[0] + 0.065)
        well_parts.append(cylinder_between(f"RetractJackBody_{sfx}", j_a, j_mid, 0.018, exterior, mats["wheel_well_rib"], vertices=10))
        well_parts.append(cylinder_between(f"RetractJackRod_{sfx}", j_mid, j_b, 0.010, exterior, mats["chrome"], vertices=10))
        hyd_pts = [
            (sign * 0.85, cy_bay - 0.10, _wing_surface_z(bvh, sign * 0.85, cy_bay - 0.10)[0] + 0.085),
            (sign * 1.25, cy_bay + 0.00, _wing_surface_z(bvh, sign * 1.25, cy_bay + 0.00)[0] + 0.082),
            (sign * 1.65, cy_bay + 0.08, _wing_surface_z(bvh, sign * 1.65, cy_bay + 0.08)[0] + 0.078),
            (sign * 1.94, cy_bay + 0.14, _wing_surface_z(bvh, sign * 1.94, cy_bay + 0.14)[0] + 0.070),
        ]
        well_parts.append(tube_from_points(f"WellHydLine_{sfx}", hyd_pts, 0.005, exterior, mats["hydraulic_brass"], resolution=1))

    # Delete temporary boolean cutter faces, normalize outward winding PER CONNECTED COMPONENT
    # (so disconnected port/starboard wingtips NEVER flip inside-out!), and apply EdgeSplit.
    bm = bmesh.new()
    bm.from_mesh(wing_obj.data)
    drop = [f for f in bm.faces if f.material_index == cut_mat_idx]
    if drop:
        bmesh.ops.delete(bm, geom=drop, context="FACES")
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0002)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    visited_f = set()
    for start_f in bm.faces:
        if start_f.index in visited_f:
            continue
        comp_f = []
        stack = [start_f]
        visited_f.add(start_f.index)
        while stack:
            cur = stack.pop()
            comp_f.append(cur)
            for e in cur.edges:
                for nf in e.link_faces:
                    if nf.index not in visited_f:
                        visited_f.add(nf.index)
                        stack.append(nf)
        bmesh.ops.recalc_face_normals(bm, faces=comp_f)
        # Verify outward winding per component using signed volume (for closed wingtips) or +Z upper skin
        comp_v = list({v for f in comp_f for v in f.verts})
        ctr = sum((v.co for v in comp_v), Vector((0.0, 0.0, 0.0))) / max(1, len(comp_v))
        svol = 0.0
        for f in comp_f:
            vs = [v.co - ctr for v in f.verts]
            for k in range(1, len(vs) - 1):
                svol += vs[0].dot(vs[k].cross(vs[k + 1])) / 6.0
        top_faces = [f for f in comp_f if f.calc_center_median().z > ctr.z + 0.01]
        top_nz = sum(f.normal.z for f in top_faces)
        if (top_faces and top_nz < 0.0) or (not top_faces and svol < 0.0):
            bmesh.ops.reverse_faces(bm, faces=comp_f)
    bm.to_mesh(wing_obj.data)
    bm.free()
    wing_obj.data.materials.pop(index=cut_mat_idx)
    bpy.data.materials.remove(cut_marker_mat)
    wing_obj.data.update()

    bpy.ops.object.select_all(action="DESELECT")
    wing_obj.select_set(True)
    bpy.context.view_layer.objects.active = wing_obj
    es_w = wing_obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    es_w.use_edge_angle = True
    es_w.split_angle = math.radians(28.0)
    es_w.use_edge_sharp = False
    bpy.ops.object.modifier_apply(modifier=es_w.name)
    set_part_tag(wing_obj, 1)

    # Build stowed in-flight main undercarriage (GearStowedL / GearStowedR):
    # flush painted outer leg-trough fairing door (airframe, part_tag=6) + recessed retracted
    # main tyre & alloy hub nestled inside the circular RLM 02 wheel well (0 upper-wing poke-through).
    for sign, sfx in ((-1.0, "L"), (1.0, "R")):
        stowed_root = empty(f"GearStowed{sfx}", (0.0, 0.0, 0.0), exterior)
        cx_bay, cy_bay_s = sign * 0.98, cy_bay
        tx_bay, ty_bay = sign * 1.985, 1.48
        # 1. Flush painted outer leg-trough fairing door covering |X|=1.25..2.02 (airframe material)
        dux, duy = tx_bay - cx_bay, ty_bay - cy_bay_s
        dist = math.hypot(dux, duy)
        ux, uy = dux / dist, duy / dist
        vx, vy = -uy, ux
        hw_d = 0.095
        door_2d = []
        # Inner curved lip hugging circular bay edge + straight trough sides + outboard semicircular cap
        p_in_a = (cx_bay + ux * 0.30 + vx * hw_d, cy_bay_s + uy * 0.30 + vy * hw_d)
        p_in_b = (cx_bay + ux * 0.30 - vx * hw_d, cy_bay_s + uy * 0.30 - vy * hw_d)
        door_2d.append(p_in_a)
        base_ang = math.atan2(uy, ux)
        for k in range(9):
            a = base_ang - math.pi * 0.5 + math.pi * (k / 8.0)
            door_2d.append((tx_bay + hw_d * math.cos(a), ty_bay + hw_d * math.sin(a)))
        door_2d.append(p_in_b)
        nd = len(door_2d)
        d_bot, d_top = [], []
        for px, py in door_2d:
            zlo, zhi = _wing_surface_z(bvh, px, py)
            d_bot.append((px, py, zlo - 0.002))
            d_top.append((px, py, min(zhi - 0.045, zlo + 0.010)))
        dv = d_bot + d_top
        df = [(i, (i + 1) % nd, nd + ((i + 1) % nd), nd + i) for i in range(nd)]
        df += [tuple(reversed(range(nd))), tuple(range(nd, 2 * nd))]
        stowed_door = mesh_object(f"GearStowedDoor_{sfx}", dv, df, exterior, mats["airframe"], smooth=True, split_angle_deg=180.0)
        stowed_door.modifiers.clear()
        bm_sd = bmesh.new()
        bm_sd.from_mesh(stowed_door.data)
        bmesh.ops.triangulate(bm_sd, faces=[f for f in bm_sd.faces if len(f.verts) > 4])
        _ensure_outward_solid(bm_sd)
        bm_sd.to_mesh(stowed_door.data)
        bm_sd.free()
        set_part_tag(stowed_door, 6)
        parent_keep(stowed_door, stowed_root)

        # 2. Retracted tyre + pressed-alloy hub nestled cleanly inside the circular bay
        #    Strictly below upper wing skin (zhi - 0.048) with zero poke-through!
        zlo_c, zhi_c = _wing_surface_z(bvh, cx_bay, cy_bay_s)
        z_tyre_bot = zlo_c + 0.006
        z_tyre_top = min(zhi_c - 0.052, zlo_c + 0.112)
        z_tyre_mid = 0.5 * (z_tyre_bot + z_tyre_top)
        tyre_h = max(0.06, z_tyre_top - z_tyre_bot)
        r_tyre_s = 0.312
        r_hub_s = 0.168
        # Build flat toroidal stowed tyre (single material: tyre)
        n_ang, n_sec = 22, 10
        r_maj = 0.5 * (r_tyre_s + r_hub_s)
        r_min_x = 0.5 * (r_tyre_s - r_hub_s)
        r_min_z = 0.5 * tyre_h
        tv, tf = [], []
        for i in range(n_ang):
            a = math.tau * i / n_ang
            ca, sa = math.cos(a), math.sin(a)
            for j in range(n_sec):
                b = math.tau * j / n_sec
                rr = r_maj + r_min_x * math.cos(b)
                zz = z_tyre_mid + r_min_z * math.sin(b)
                tv.append((cx_bay + rr * ca, cy_bay_s + rr * sa, zz))
        for i in range(n_ang):
            ni = (i + 1) % n_ang
            for j in range(n_sec):
                nj = (j + 1) % n_sec
                tf.append((i * n_sec + j, ni * n_sec + j, ni * n_sec + nj, i * n_sec + nj))
        stowed_tyre = mesh_object(f"GearStowedTyre_{sfx}", tv, tf, exterior, mats["tyre"], smooth=True, split_angle_deg=180.0)
        parent_keep(stowed_tyre, stowed_root)

        stowed_hub = cylinder(
            f"GearStowedHub_{sfx}", (cx_bay, cy_bay_s, z_tyre_mid),
            r_hub_s + 0.008, tyre_h * 0.72, exterior, mats["metal_hub"], axis=(0.0, 0.0, 1.0), vertices=22,
        )
        parent_keep(stowed_hub, stowed_root)

    return well_parts


def build_d9_gear(
    air_grp: dict[str, list[dict]],
    hw_grp: dict[str, list[dict]],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> None:
    """Build articulated D-9 main undercarriage (Z_min = -2.17 m) and tail gear (Z_min = -1.02 m)."""
    r_outer = 0.340  # 700x175 mm main tyre
    half_w = 0.088
    r_rim = r_outer * 0.51
    wheel_z = MAIN_WHEEL_Z_MIN + r_outer  # -1.830 m -> Z_min = -2.170 m

    for side, suffix, sign in (("l", "L", -1.0), ("r", "R", 1.0)):
        pivot = Vector((sign * 1.985, 1.36, -0.40))
        gear_empty = empty(f"GearMain{suffix}", pivot, exterior)

        wheel_center = Vector((sign * 1.65, 1.68, wheel_z))
        # Detailed 5-groove treaded tyre + pressed-alloy hub
        tread_g = 0.0065
        prof = [
            (-half_w * 0.72, r_rim, False), (-half_w * 0.88, r_rim + 0.014, False),
            (-half_w * 0.99, r_rim + 0.056, False), (-half_w * 0.96, r_outer - 0.042, False),
            (-half_w * 0.78, r_outer - 0.012, True), (-half_w * 0.62, r_outer - 0.003, True),
            (-half_w * 0.56, r_outer - tread_g, True), (-half_w * 0.50, r_outer - 0.002, True),
            (-half_w * 0.34, r_outer - 0.001, True), (-half_w * 0.28, r_outer - tread_g, True),
            (-half_w * 0.22, r_outer, True), (-half_w * 0.06, r_outer, True),
            (0.0, r_outer - tread_g, True), (half_w * 0.06, r_outer, True),
            (half_w * 0.22, r_outer, True), (half_w * 0.28, r_outer - tread_g, True),
            (half_w * 0.34, r_outer - 0.001, True), (half_w * 0.50, r_outer - 0.002, True),
            (half_w * 0.56, r_outer - tread_g, True), (half_w * 0.62, r_outer - 0.003, True),
            (half_w * 0.78, r_outer - 0.012, True), (half_w * 0.96, r_outer - 0.042, False),
            (half_w * 0.99, r_rim + 0.056, False), (half_w * 0.88, r_rim + 0.014, False),
            (half_w * 0.72, r_rim, False),
        ]
        n_rad = 24
        n_p = len(prof)
        verts, faces, tread_flags = [], [], []
        for i in range(n_rad):
            ang = math.tau * i / n_rad
            ca, sa = math.cos(ang), math.sin(ang)
            for xo, r, _ in prof:
                verts.append((wheel_center.x + xo, wheel_center.y + r * ca, wheel_center.z + r * sa))
        for i in range(n_rad):
            ni = (i + 1) % n_rad
            for j in range(n_p - 1):
                faces.append((i * n_p + j, i * n_p + j + 1, ni * n_p + j + 1, ni * n_p + j))
                tread_flags.append(prof[j][2] and prof[j + 1][2])
        tyre_obj = mesh_object(f"GearTyreDetailed_{suffix}", verts, faces, exterior, mats["tyre"], smooth=True)
        tyre_obj.data.materials.append(mats["tyre_tread"])
        for poly, is_tr in zip(tyre_obj.data.polygons, tread_flags):
            if is_tr:
                poly.material_index = 1

        inboard_x = wheel_center.x - sign * (half_w * 0.62)
        outboard_x = wheel_center.x + sign * (half_w * 0.66)
        wheel_spin_parts = [
            tyre_obj,
            cylinder(f"GearRim_{suffix}", tuple(wheel_center), r_rim + 0.005, half_w * 1.24, exterior, mats["metal_hub"], axis=(1.0, 0.0, 0.0), vertices=24),
            cylinder(f"GearHubRecess_{suffix}", (inboard_x + sign * 0.015, wheel_center.y, wheel_center.z), r_rim * 0.80, 0.018, exterior, mats["dark"], axis=(1.0, 0.0, 0.0), vertices=20),
            tube_from_points(f"GearRimBead_{suffix}", [
                (inboard_x + sign * 0.003, wheel_center.y + (r_rim * 0.86) * math.cos(math.tau * k / 20), wheel_center.z + (r_rim * 0.86) * math.sin(math.tau * k / 20))
                for k in range(21)
            ], 0.013, exterior, mats["metal_hub"], resolution=1),
            cylinder(f"GearAxleCap_{suffix}", (inboard_x - sign * 0.006, wheel_center.y, wheel_center.z), 0.044, 0.036, exterior, mats["metal_strut"], axis=(1.0, 0.0, 0.0), vertices=12),
        ]
        for k in range(8):
            ang = math.tau * k / 8.0
            sa_v = Vector((inboard_x - sign * 0.002, wheel_center.y + 0.038 * math.cos(ang), wheel_center.z + 0.038 * math.sin(ang)))
            sb_v = Vector((inboard_x + sign * 0.004, wheel_center.y + (r_rim * 0.84) * math.cos(ang), wheel_center.z + (r_rim * 0.84) * math.sin(ang)))
            wheel_spin_parts.append(cylinder_between(f"GearSpoke{k}_{suffix}", sa_v, sb_v, 0.013, exterior, mats["metal_hub"], vertices=8))

        brake_parts = [
            cylinder(f"GearBrakeDrum_{suffix}", (outboard_x, wheel_center.y, wheel_center.z), r_rim * 0.72, 0.044, exterior, mats["dark"], axis=(1.0, 0.0, 0.0), vertices=18)
        ]

        # Longer D-9 oleo strut (angled forward & slightly inward) + drag brace + torque scissors
        p_top = pivot
        p_bot = Vector((sign * 1.84, 1.68, wheel_z))
        axis = (p_bot - p_top).normalized()
        length = (p_bot - p_top).length
        along = lambda t: p_top + axis * (t * length)
        aft = (Vector((0.0, -1.0, 0.0)) - axis * Vector((0.0, -1.0, 0.0)).dot(axis)).normalized()
        out_dir = (Vector((sign, 0.0, 0.0)) - axis * Vector((sign, 0.0, 0.0)).dot(axis)).normalized()

        upper_parts = [
            cylinder_between(f"GearUpperStrut_{suffix}", p_top, along(0.66), 0.050, exterior, mats["metal_strut"], vertices=16),
            cylinder_between(f"GearDragBrace_{suffix}", Vector((sign * 1.60, 1.32, -0.40)), along(0.40), 0.025, exterior, mats["metal_strut"], vertices=10),
            cylinder_between(f"OleoGlandSeal_{suffix}", along(0.62), along(0.68), 0.054, exterior, mats["dark"], vertices=16),
        ]
        lower_parts = [
            cylinder_between(f"OleoChromePiston_{suffix}", along(0.56), p_bot, 0.036, exterior, mats["chrome"], vertices=16),
            cylinder_between(f"GearAxleStub_{suffix}", p_bot, wheel_center, 0.035, exterior, mats["metal_strut"], vertices=12),
        ]
        lug_hi = along(0.58) + aft * 0.048
        knuckle = along(0.76) + aft * 0.140
        lug_lo = along(0.94) + aft * 0.044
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

        brake_pts = [
            along(0.08) + aft * 0.048,
            along(0.35) + aft * 0.054,
            along(0.62) + aft * 0.058,
            along(0.76) + aft * 0.108,
            along(0.90) + aft * 0.075,
            p_bot + Vector((-sign * 0.05, -0.02, 0.02)),
            Vector((wheel_center.x + sign * 0.06, wheel_center.y, wheel_center.z)),
        ]
        upper_parts.append(tube_from_points(f"BrakeHose_{suffix}", brake_pts, 0.007, exterior, mats["dark"], resolution=1))
        lower_parts.append(cylinder_between(f"BrakeUnion_{suffix}", brake_pts[-2], brake_pts[-1], 0.010, exterior, mats["hydraulic_brass"], vertices=8))

        # Broad Huber-matched two-piece Fw 190 D-9 articulated main gear doors (part_tag=6, JV 44 Red):
        # Upper tapered cambered leg fairing + broad curved triangular lower wheel spat
        # meeting cleanly at the oleo gland seal (matching Huber side view).
        fwd_dir = (Vector((0.0, 1.0, 0.0)) - axis * Vector((0.0, 1.0, 0.0)).dot(axis)).normalized()
        up_stations = [
            (-0.01, 0.165, 0.068),
            (0.16, 0.155, 0.067),
            (0.35, 0.140, 0.066),
            (0.54, 0.124, 0.066),
            (0.68, 0.112, 0.066),
        ]
        n_u = 6
        ring_sz = 2 * n_u
        u_thick = 0.012
        u_verts = []
        for t_s, hw_c, off_out in up_stations:
            c_pt = along(t_s) + out_dir * off_out + fwd_dir * (-0.010)
            for j in range(n_u):
                s = -1.0 + 2.0 * j / (n_u - 1)
                camber = 0.005 * (1.0 - s * s)
                u_verts.append(tuple(c_pt + fwd_dir * (s * hw_c) + out_dir * (u_thick * 0.5 + camber)))
            for j in range(n_u - 1, -1, -1):
                s = -1.0 + 2.0 * j / (n_u - 1)
                u_verts.append(tuple(c_pt + fwd_dir * (s * hw_c) - out_dir * (u_thick * 0.5)))
        u_faces = []
        for k in range(len(up_stations) - 1):
            b0, b1 = k * ring_sz, (k + 1) * ring_sz
            for j in range(ring_sz):
                nj = (j + 1) % ring_sz
                u_faces.append((b0 + j, b0 + nj, b1 + nj, b1 + j))
        u_faces.append(tuple(reversed(range(ring_sz))))
        last_b = (len(up_stations) - 1) * ring_sz
        u_faces.append(tuple(range(last_b, last_b + ring_sz)))
        door_up = mesh_object(f"GearDoor_{suffix}", u_verts, u_faces, exterior, mats["airframe"], smooth=True, split_angle_deg=180.0)
        door_up.modifiers.clear()
        bm_du = bmesh.new()
        bm_du.from_mesh(door_up.data)
        bmesh.ops.triangulate(bm_du, faces=[f for f in bm_du.faces if len(f.verts) > 4])
        _ensure_outward_solid(bm_du)
        bm_du.to_mesh(door_up.data)
        bm_du.free()
        bpy.ops.object.select_all(action="DESELECT")
        door_up.select_set(True)
        bpy.context.view_layer.objects.active = door_up
        es_du = door_up.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        es_du.use_edge_angle = True
        es_du.split_angle = math.radians(42.0)
        bpy.ops.object.modifier_apply(modifier=es_du.name)
        set_part_tag(door_up, 6)
        upper_parts.append(door_up)
        for td in (0.20, 0.50):
            pa = along(td)
            pb = pa + out_dir * 0.066 + fwd_dir * (-0.010)
            upper_parts.append(cylinder_between(f"DoorBracket_{suffix}_{td:.2f}", pa, pb, 0.009, exterior, mats["metal_strut"], vertices=8))

        # Articulated lower wheel-hub cover extending up to overlap upper door bottom cleanly at t=0.64!
        # Positioned outboard along the leg line (clear of chrome piston and aft torque scissors).
        lo_stations = [
            (0.64, 0.088, 0.072),
            (0.76, 0.115, 0.072),
            (0.88, 0.175, 0.072),
            (0.98, 0.230, 0.072),
        ]
        neck_pt = along(0.64) + out_dir * 0.074
        p_hub_out = p_bot + out_dir * 0.074
        # Build smooth closed D-shaped/teardrop lower door in plane parallel to leg outboard face
        x_lo_mid = 0.5 * (neck_pt.x + p_hub_out.x)
        # Follow leg cant in X from neck_pt.x down to p_hub_out.x as a function of Z
        def _lo_x(pz: float) -> float:
            frac = max(0.0, min(1.25, (neck_pt.z - pz) / max(0.05, neck_pt.z - p_hub_out.z)))
            return neck_pt.x + (p_hub_out.x - neck_pt.x) * frac

        z_top_lo = neck_pt.z + 0.024
        y_top_aft = neck_pt.y - 0.112
        y_top_fwd = neck_pt.y + 0.108
        yc_lo, zc_lo = wheel_center.y, wheel_center.z
        r_cov = 0.278  # broad Huber teardrop spat (bottom at -2.108 m, 6.2 cm above -2.170 m runway!)
        prof_yz: list[tuple[float, float]] = [(y_top_fwd, z_top_lo), (y_top_aft, z_top_lo)]
        n_arc_lo = 18
        a_start = math.atan2((z_top_lo - 0.24) - zc_lo, (y_top_aft - 0.06) - yc_lo)
        a_end = math.atan2((z_top_lo - 0.24) - zc_lo, (y_top_fwd + 0.06) - yc_lo)
        if a_end > a_start:
            a_end -= math.tau
        for i in range(n_arc_lo + 1):
            a = a_start + (a_end - a_start) * (i / n_arc_lo)
            prof_yz.append((yc_lo + r_cov * math.cos(a), zc_lo + r_cov * math.sin(a)))
        n_pl = len(prof_yz)
        half_tl = 0.006
        lo_verts = [(_lo_x(pz) - sign * half_tl, py, pz) for py, pz in prof_yz] + [
            (_lo_x(pz) + sign * half_tl, py, pz) for py, pz in prof_yz
        ]
        lo_faces = [
            (i, (i + 1) % n_pl, n_pl + ((i + 1) % n_pl), n_pl + i)
            for i in range(n_pl)
        ] + [tuple(reversed(range(n_pl))), tuple(range(n_pl, 2 * n_pl))]
        door_lo = mesh_object(f"GearDoorLower_{suffix}", lo_verts, lo_faces, exterior, mats["airframe"], smooth=True, split_angle_deg=180.0)
        door_lo.modifiers.clear()
        bm_dl = bmesh.new()
        bm_dl.from_mesh(door_lo.data)
        bmesh.ops.triangulate(bm_dl, faces=[f for f in bm_dl.faces if len(f.verts) > 4])
        _ensure_outward_solid(bm_dl)
        bm_dl.to_mesh(door_lo.data)
        bm_dl.free()
        bpy.ops.object.select_all(action="DESELECT")
        door_lo.select_set(True)
        bpy.context.view_layer.objects.active = door_lo
        es_dl = door_lo.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        es_dl.use_edge_angle = True
        es_dl.split_angle = math.radians(42.0)
        bpy.ops.object.modifier_apply(modifier=es_dl.name)
        set_part_tag(door_lo, 6)
        lower_parts.append(door_lo)
        lower_parts.append(cylinder_between(
            f"DoorLowerBracket_{suffix}", p_bot, p_hub_out, 0.010, exterior, mats["metal_strut"], vertices=8
        ))

        assembly = join_meshes(f"GearAssembly{suffix}", upper_parts, exterior)
        repivot_and_parent(assembly, pivot, gear_empty)

        oleo_empty = empty(f"GearOleo{suffix}", wheel_center, exterior)
        parent_keep(oleo_empty, gear_empty)
        oleo_piston = join_meshes(f"GearOleoPiston{suffix}", lower_parts + brake_parts, exterior)
        repivot_and_parent(oleo_piston, wheel_center, oleo_empty)

        wheel_empty = empty(f"GearWheel{suffix}", wheel_center, exterior)
        parent_keep(wheel_empty, oleo_empty)
        wheel_mesh = join_meshes(f"GearTyreHub{suffix}", wheel_spin_parts, exterior)
        repivot_and_parent(wheel_mesh, wheel_center, wheel_empty)

    # Tail gear (aircraft.json contact = [-4.67, 0.0, 1.02] -> Y=-4.67, Z_min=-1.020 m)
    # Sculpted Fw 190 D-9 oleo barrel + scissor collar + angled trailing fork (matching Huber tail detail)
    tail_pivot = Vector((0.0, -4.60, -0.18))
    tail_empty = empty("GearTail", tail_pivot, exterior)
    tail_r = 0.155
    tail_wheel_center = Vector((0.0, -4.67, TAIL_WHEEL_Z_MIN + tail_r))  # -0.865 m -> Z_min = -1.020 m
    tail_strut_parts = [
        cylinder_between("GearTailCollar", (0.0, -4.60, -0.14), (0.0, -4.61, -0.34), 0.052, exterior, mats["dark"], vertices=16),
        cylinder_between("GearTailUpperStrut", (0.0, -4.60, -0.26), (0.0, -4.63, -0.58), 0.036, exterior, mats["metal_strut"], vertices=14),
        cylinder_between("GearTailPiston", (0.0, -4.63, -0.54), (0.0, -4.64, tail_wheel_center.z + 0.14), 0.026, exterior, mats["chrome"], vertices=14),
        cylinder_between("GearTailDragLink", (0.0, -4.46, -0.24), (0.0, -4.62, -0.50), 0.016, exterior, mats["metal_strut"], vertices=10),
        cylinder_between("GearTailForkL", (-0.056, -4.62, tail_wheel_center.z + 0.18), (-0.056, -4.67, tail_wheel_center.z), 0.015, exterior, mats["metal_strut"], vertices=10),
        cylinder_between("GearTailForkR", (0.056, -4.62, tail_wheel_center.z + 0.18), (0.056, -4.67, tail_wheel_center.z), 0.015, exterior, mats["metal_strut"], vertices=10),
        cylinder_between("GearTailYoke", (-0.060, -4.62, tail_wheel_center.z + 0.17), (0.060, -4.62, tail_wheel_center.z + 0.17), 0.020, exterior, mats["metal_strut"], vertices=10),
        cylinder_between("GearTailAxle", (-0.064, -4.67, tail_wheel_center.z), (0.064, -4.67, tail_wheel_center.z), 0.015, exterior, mats["metal_strut"], vertices=10),
    ]
    tail_asm = join_meshes("GearAssemblyTail", tail_strut_parts, exterior)
    repivot_and_parent(tail_asm, tail_pivot, tail_empty)

    tail_wheel_empty = empty("GearWheelTail", tail_wheel_center, exterior)
    parent_keep(tail_wheel_empty, tail_empty)
    tail_wheel_parts = [
        cylinder("GearTailTyre", tuple(tail_wheel_center), tail_r, 0.090, exterior, mats["tyre"], axis=(1.0, 0.0, 0.0), vertices=22),
        cylinder("GearTailHub", tuple(tail_wheel_center), 0.078, 0.096, exterior, mats["metal_hub"], axis=(1.0, 0.0, 0.0), vertices=16),
    ]
    tail_wheel_mesh = join_meshes("GearTyreHubTail", tail_wheel_parts, exterior)
    repivot_and_parent(tail_wheel_mesh, tail_wheel_center, tail_wheel_empty)


# ---------------------------------------------------------------------------
# Canopy & Exterior Cockpit + Fallback Cockpit
# ---------------------------------------------------------------------------


def build_d9_canopy(
    air_grp: dict[str, list[dict]],
    hw_grp: dict[str, list[dict]],
    glass_isls: list[dict],
    hull_objs: list[bpy.types.Object],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> None:
    """Build clear armoured windscreen (Canopy), sliding Erla hood (CanopyHood), and exterior tub."""
    main_glass_isls = shift_islands([isl for isl in glass_isls if isl["n_faces"] > 50], dy=BASE_DY)
    inner_sight_glass = shift_islands([isl for isl in glass_isls if isl["n_faces"] <= 50], dy=BASE_DY)

    raw_glass = fw8.make_mesh_from_islands(
        "CanopyGlassIntact", main_glass_isls, exterior, mats["glass"], decimate_ratio=1.0, split_angle_deg=180.0
    )
    canopy_windscreen = fw8._bisect_segment(raw_glass, None, "Canopy", CANOPY_HOOD_SPLIT_Y, None, exterior, mats["glass"])
    hood_glass_obj = fw8._bisect_segment(raw_glass, None, "CanopyHoodGlass", None, CANOPY_HOOD_SPLIT_Y, exterior, mats["glass"])
    bpy.data.objects.remove(raw_glass, do_unlink=True)
    canopy_windscreen = fw8.seal_canopy_front_to_cowl(canopy_windscreen, hull_objs, mats["glass"], exterior)

    canopy_hood_empty = empty("CanopyHood", (0.0, 0.0, 0.0), exterior)
    parent_keep(canopy_hood_empty, canopy_windscreen)
    parent_keep(hood_glass_obj, canopy_hood_empty)

    if air_grp["hood_frames"]:
        hood_frame_obj = fw8.make_mesh_from_islands(
            "CanopyHoodFrame", shift_islands(air_grp["hood_frames"], dy=BASE_DY),
            exterior, mats["airframe"], split_angle_deg=42.0,
        )
        set_part_tag(hood_frame_obj, 4)
        parent_keep(hood_frame_obj, canopy_hood_empty)

    # Exterior cockpit details visible through canopy in gallery/chase view (hidden in hero cockpit)
    legacy_parts = []
    if air_grp["canopy_frames"]:
        cf_obj = fw8.make_mesh_from_islands(
            "CanopyFramesPainted", shift_islands(air_grp["canopy_frames"], dy=BASE_DY),
            exterior, mats["airframe"], split_angle_deg=42.0,
        )
        set_part_tag(cf_obj, 4)
        legacy_parts.append(cf_obj)
    if inner_sight_glass:
        legacy_parts.append(fw8.make_mesh_from_islands("ExtSightGlass", inner_sight_glass, exterior, mats["glass"], split_angle_deg=45.0))

    # Clean, non-protruding interior tub, armoured headrest, panel, and Revi 16B sight
    legacy_parts.extend([
        box("ExtCockpitFloor", (0.0, -0.08, 0.02), (0.48, 1.15, 0.04), exterior, mats["interior"]),
        box("ExtCockpitPanel", (0.0, 0.44, 0.44), (0.46, 0.05, 0.34), exterior, mats["cockpit_dark"], rotation=(math.radians(-8.0), 0.0, 0.0)),
        box("ExtCockpitGlare", (0.0, 0.48, 0.62), (0.44, 0.14, 0.03), exterior, mats["leather"], rotation=(math.radians(-14.0), 0.0, 0.0)),
        box("ExtSeatBack", (0.0, -0.39, 0.25), (0.36, 0.05, 0.36), exterior, mats["leather"]),
        box("ExtHeadArmour", (0.0, -0.46, 0.62), (0.30, 0.03, 0.26), exterior, mats["cockpit_dark"]),
        box("ExtHeadrest", (0.0, -0.41, 0.68), (0.14, 0.06, 0.10), exterior, mats["leather"]),
        box("ExtReviBase", (0.0, 0.46, 0.68), (0.08, 0.09, 0.05), exterior, mats["cockpit_dark"]),
        box("ExtReviGlass", (0.0, 0.44, 0.74), (0.14, 0.008, 0.09), exterior, mats["glass"]),
    ])
    if legacy_parts:
        join_meshes("CanopyFrameLegacy", legacy_parts, exterior)


def build_legacy_cockpit_fallback(cockpit_col: bpy.types.Collection, mats: dict[str, bpy.types.Material]) -> bpy.types.Object:
    """Lightweight fallback cockpit tub + 7 live needles for --legacy-cockpit compatibility."""
    root = empty("CockpitInterior", (0.0, 0.0, 0.0), cockpit_col)
    parts = [
        box("LegacyFloor", (0.0, -0.05, -0.10), (0.56, 1.15, 0.04), cockpit_col, mats["interior"]),
        box("LegacyPanel", (0.0, 0.46, 0.43), (0.48, 0.04, 0.34), cockpit_col, mats["cockpit_dark"]),
        box("LegacySeat", (0.0, -0.34, 0.22), (0.36, 0.06, 0.44), cockpit_col, mats["leather"]),
    ]
    static = join_meshes("CockpitStatic", parts, cockpit_col)
    parent_keep(static, root)
    needles = [
        ("NeedleAirspeed", (-0.11, 0.435, 0.50), 0.024),
        ("NeedleAltimeter", (0.00, 0.435, 0.50), 0.024),
        ("NeedleRpm", (0.11, 0.435, 0.50), 0.024),
        ("NeedleManifold", (-0.11, 0.435, 0.41), 0.022),
        ("NeedleCoolant", (0.00, 0.435, 0.41), 0.022),
        ("NeedleFuel", (0.11, 0.435, 0.41), 0.022),
        ("NeedleOil", (0.18, 0.435, 0.41), 0.018),
    ]
    for nname, pos, length in needles:
        nd = gauge_needle(nname, pos, length, cockpit_col, mats["needle"])
        parent_keep(nd, root)
    return root


# ---------------------------------------------------------------------------
# 4K UV-space World Geometry Buffers (pos.npy, nrm.npy, tag.npy)
# ---------------------------------------------------------------------------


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

        if copy.data.color_attributes.get("part_tag") is None:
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
        print(f"[fw190-d9] baked {out_npy} ({arr.shape})")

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
    mgg8_glb = root / "art" / "reference-models" / "fw190-a8r6-mgg8" / "focke-wulf_fw_190_a-8r6.glb"
    model_dir = root / "game" / "assets" / "aircraft" / ID / "model"
    source_dir = root / "art" / "aircraft" / ID
    texture_dir = model_dir / "textures"
    texture_dir.mkdir(parents=True, exist_ok=True)
    source_dir.mkdir(parents=True, exist_ok=True)

    # 1. Import CC0 mgg8 Fw 190 A-8/R6 base mesh, level, and align thrust line to THRUST_Z=0.0
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=str(mgg8_glb))

    pitch_rad = math.radians(fw8.MGG8_PITCH_DEG)
    m_rot = Matrix.Rotation(-pitch_rad, 4, "X") @ Matrix.Rotation(math.pi, 4, "Z")
    for obj in list(bpy.context.scene.objects):
        if obj.type == "MESH":
            obj.data.transform(m_rot @ obj.matrix_world)
            obj.matrix_world = Matrix.Identity(4)

    cowl_pts = [v.co for v in bpy.data.objects["Object_12"].data.vertices]
    raw_tz = 0.5 * (min(p.z for p in cowl_pts) + max(p.z for p in cowl_pts))
    raw_ny = max(v.co.y for o in bpy.context.scene.objects if o.type == "MESH" for v in o.data.vertices)
    shift = Vector((0.0, fw8.NOSE_Y - raw_ny, THRUST_Z - raw_tz))
    for obj in list(bpy.context.scene.objects):
        if obj.type == "MESH":
            obj.data.transform(Matrix.Translation(shift))

    bpy.ops.object.select_all(action="DESELECT")
    for n in ("Object_4", "Object_5", "Object_6"):
        bpy.data.objects[n].select_set(True)
    bpy.context.view_layer.objects.active = bpy.data.objects["Object_4"]
    bpy.ops.object.join()
    airframe_src = bpy.context.view_layer.objects.active

    air_islands = fw8.extract_islands(airframe_src, weld_dist=0.0003)
    hw_islands = fw8.extract_islands(bpy.data.objects["Object_8"], weld_dist=0.0002)
    glass_islands = fw8.extract_islands(bpy.data.objects["Object_10"], weld_dist=0.0002)
    nav_green_isl = fw8.extract_islands(bpy.data.objects["Object_14"], weld_dist=0.0002)
    nav_red_isl = fw8.extract_islands(bpy.data.objects["Object_16"], weld_dist=0.0002)

    air_grp = fw8.classify_airframe(air_islands)
    hw_grp = fw8.classify_hardware(hw_islands)

    # Exact wing span normalization (mgg8 10.508 m -> D-9 10.500 m)
    wing_pts = [p for isl in air_grp["wings"] for p in isl["coords"]]
    span_x = max(p.x for p in wing_pts) - min(p.x for p in wing_pts)
    wing_sx = SPAN / max(span_x, 1e-4)

    # 2. Rebuild cleanly into Iron Skies collections & D-9 contract nodes
    reset_scene()
    exterior = new_collection("EXTERIOR")
    cockpit = new_collection("COCKPIT")
    mats = create_materials(str(texture_dir))

    # --- Fuselage (Jumo 213A nose + open cockpit bay + +0.55 m aft plug) ---
    f_front, f_center, f_rear = build_and_slice_d9_fuselage(
        shift_islands(air_grp["fuselage"], dy=BASE_DY),
        shift_islands(air_grp["aft_spine"], dy=BASE_DY),
        mats,
        exterior,
    )

    # --- Control surfaces with exact 3D leading-edge pivots ---
    def fit_le_pivot(pts: list[Vector]) -> Vector:
        xs = [p.x for p in pts]
        x0, x1 = min(xs), max(xs)
        endpoints: list[Vector] = []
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

    def build_hinged(name: str, isls: list[dict], decimate: float, tag_id: int):
        all_pts = [p for isl in isls for p in isl["coords"]]
        pivot = fit_le_pivot(all_pts)
        obj = fw8.make_mesh_from_islands(
            name, isls, exterior, mats["airframe"], pivot=pivot, decimate_ratio=decimate, split_angle_deg=180.0
        )
        # Clean stray open/nonmanifold edges on decimated mgg8 control surfaces before EdgeSplit
        bm_h = bmesh.new()
        bm_h.from_mesh(obj.data)
        bmesh.ops.remove_doubles(bm_h, verts=bm_h.verts, dist=0.0025)
        bmesh.ops.dissolve_degenerate(bm_h, edges=bm_h.edges, dist=0.001)
        bm_h.edges.ensure_lookup_table()
        bm_h.faces.ensure_lookup_table()
        # Drop any internal faces attached to >2-face nonmanifold edges (smallest area first)
        for _ in range(6):
            nm_edges = [e for e in bm_h.edges if len(e.link_faces) > 2]
            if not nm_edges:
                break
            drop_f = set()
            for e in nm_edges:
                fs = sorted(e.link_faces, key=lambda f: f.calc_area())
                for f in fs[:-2]:
                    drop_f.add(f)
            if not drop_f:
                break
            bmesh.ops.delete(bm_h, geom=list(drop_f), context="FACES")
            bmesh.ops.remove_doubles(bm_h, verts=bm_h.verts, dist=0.001)
        b_edges = [e for e in bm_h.edges if e.is_boundary]
        if b_edges:
            bmesh.ops.holes_fill(bm_h, edges=b_edges, sides=0)
        # Re-check nonmanifold after hole-fill
        for _ in range(4):
            nm_edges = [e for e in bm_h.edges if len(e.link_faces) > 2]
            if not nm_edges:
                break
            drop_f = set()
            for e in nm_edges:
                fs = sorted(e.link_faces, key=lambda f: f.calc_area())
                for f in fs[:-2]:
                    drop_f.add(f)
            if not drop_f:
                break
            bmesh.ops.delete(bm_h, geom=list(drop_f), context="FACES")
        ngons = [f for f in bm_h.faces if len(f.verts) > 4]
        if ngons:
            bmesh.ops.triangulate(bm_h, faces=ngons)
        _ensure_outward_solid(bm_h)
        bm_h.to_mesh(obj.data)
        bm_h.free()
        for p in obj.data.polygons:
            p.use_smooth = True
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        es = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        es.use_edge_angle = True
        es.split_angle = math.radians(28.0)
        es.use_edge_sharp = False
        bpy.ops.object.modifier_apply(modifier=es.name)
        set_part_tag(obj, tag_id)
        return obj

    # Align horizontal tailplane + elevators to Huber 3-view (LE Y=-4.24, Elevator TE Y=-5.14, cleanly clear of rudder post Y=-5.295)
    tail_dy = BASE_DY + PLUG_SHIFT_Y + 0.11  # -0.66 m
    build_hinged("FlapL", shift_islands(air_grp["flap_l"], dy=BASE_DY, sx=wing_sx), 0.13, 5)
    build_hinged("FlapR", shift_islands(air_grp["flap_r"], dy=BASE_DY, sx=wing_sx), 0.13, 5)
    build_hinged("AileronL", shift_islands(air_grp["aileron_l"], dy=BASE_DY, sx=wing_sx), 0.13, 5)
    build_hinged("AileronR", shift_islands(air_grp["aileron_r"], dy=BASE_DY, sx=wing_sx), 0.13, 5)
    build_hinged("ElevatorL", shift_islands(air_grp["elevator_l"], dy=tail_dy), 0.12, 2)
    build_hinged("ElevatorR", shift_islands(air_grp["elevator_r"], dy=tail_dy), 0.12, 2)

    # --- Enlarged D-9 Vertical Fin & Broad-Chord Rudder ---
    fin_obj, _ = build_d9_fin_and_rudder(mats, exterior)

    # --- Wing, Fillets, & Carved RLM 02 Wheel Wells ---
    wing_obj = fw8.make_mesh_from_islands(
        "Wing", shift_islands(air_grp["wings"], dy=BASE_DY, sx=wing_sx),
        exterior, mats["airframe"], decimate_ratio=0.145, split_angle_deg=180.0,
    )
    # Trim any center-wing faces inside cockpit_geometry.toml intrusion box [-0.36,-0.67,-0.02]..[0.36,0.70,0.90]
    bm_w = bmesh.new()
    bm_w.from_mesh(wing_obj.data)
    drop_w = [
        f for f in bm_w.faces
        if abs(f.calc_center_median().x) < 0.36 and -0.68 <= f.calc_center_median().y <= 0.70 and f.calc_center_median().z > -0.04
    ]
    if drop_w:
        bmesh.ops.delete(bm_w, geom=drop_w, context="FACES")
    bm_w.to_mesh(wing_obj.data)
    bm_w.free()
    wing_obj.data.update()
    set_part_tag(wing_obj, 1)

    well_hw_parts = carve_and_build_d9_wheel_wells(wing_obj, mats, exterior)

    tp_obj = fw8.make_mesh_from_islands("Tailplane", shift_islands(air_grp["tailplane"], dy=tail_dy),
                                        exterior, mats["airframe"], decimate_ratio=0.12, split_angle_deg=28.0)
    set_part_tag(tp_obj, 8)

    fillets_obj = fw8.make_mesh_from_islands("WingFillets", shift_islands(air_grp["fillets"], dy=BASE_DY),
                                             exterior, mats["airframe"], decimate_ratio=0.45, split_angle_deg=42.0)
    set_part_tag(fillets_obj, 1)

    # Keep only the inboard wing-root MG 151/20 fairings (islands 7, 8); drop A-8 BMW cowl & outboard cannon blisters
    inboard_root_isls = [
        isl for isl in air_grp["details_painted"]
        if 0.45 < abs(isl["ctr"].x) < 0.90 and isl["ctr"].y < 1.50
    ]
    root_fairings = []
    if inboard_root_isls:
        rf_obj = fw8.make_mesh_from_islands("WingRootFairings", shift_islands(inboard_root_isls, dy=BASE_DY),
                                            exterior, mats["airframe"], decimate_ratio=0.65, split_angle_deg=38.0)
        set_part_tag(rf_obj, 1)
        root_fairings.append(rf_obj)

    # --- Jumo 213A Annular Radiator, 12 Gills, 6+6 Exhausts, Supercharger, Guns ---
    jumo_af_parts, jumo_hw_parts = build_jumo_cowl_and_details(f_front, wing_obj, mats, exterior)

    # --- Pointed D-9 Spinner & 3.50 m VS 111 Propeller ---
    spinner_obj, sp_hw_parts = build_d9_propeller_and_spinner(mats, exterior)

    # --- Pitot & Nav Lights (JV 44 Platzschutzstaffel "Red 1" flew clean interceptor configuration without ETC 504 rack) ---
    extra_hw = []
    pitot_isls = [isl for isl in hw_grp["pitot_and_aerial"] if abs(isl["ctr"].x) > 3.5]
    if pitot_isls:
        extra_hw.append(fw8.make_mesh_from_islands("Pitot", shift_islands(pitot_isls, dy=BASE_DY, sx=wing_sx),
                                                   exterior, mats["gun_metal"], split_angle_deg=42.0))
    if nav_green_isl:
        extra_hw.append(fw8.make_mesh_from_islands("NavGreen", shift_islands(nav_green_isl, dy=BASE_DY, sx=wing_sx),
                                                   exterior, mats["starboard_lens"], split_angle_deg=60.0))
    if nav_red_isl:
        extra_hw.append(fw8.make_mesh_from_islands("NavRed", shift_islands(nav_red_isl, dy=BASE_DY, sx=wing_sx),
                                                   exterior, mats["port_lens"], split_angle_deg=60.0))

    join_meshes(
        "ExteriorStatic",
        [wing_obj, fin_obj, tp_obj, fillets_obj, spinner_obj] + root_fairings + jumo_af_parts,
        exterior,
    )
    join_meshes(
        "ExteriorHardware",
        well_hw_parts + jumo_hw_parts + sp_hw_parts + extra_hw,
        exterior,
    )

    # --- Canopy, Exterior Cockpit & Fallback Cockpit ---
    build_d9_canopy(air_grp, hw_grp, glass_islands, [f_front, f_center], mats, exterior)
    build_legacy_cockpit_fallback(cockpit, mats)

    # --- Articulated Undercarriage (Z_min = -2.17 m main / -1.02 m tail) ---
    build_d9_gear(air_grp, hw_grp, mats, exterior)

    empty("DamageSmokeAnchor", (0.0, _y(1.35), _z(0.10)), exterior)

    # 3. Single 4K non-overlapping UV atlas for all `airframe` meshes + UVs for hardware
    painted = textured_objects(collection_objects(exterior), "airframe")
    atlas_unwrap(painted, margin=0.0025)
    others = [
        obj for obj in collection_objects(exterior) + collection_objects(cockpit)
        if obj.type == "MESH" and obj not in painted
    ]
    uv_unwrap_all(others)

    # 4. Bake 2K Cycles AO + 4K geometry buffers -> synthesize 4K PBR maps
    ao_path = str(texture_dir / "fw190d_camo_ao.png")
    if not fast:
        cache_dir = os.path.expanduser("~/.cache/iron-skies/agy-fw190d9/skin_bake")
        os.makedirs(cache_dir, exist_ok=True)
        bake_atlas_ao(painted, ao_path, size=2048)
        shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))
        bake_geometry_buffers(painted, cache_dir, size=4096)

        subprocess.run(
            [
                "python3",
                str(Path(__file__).resolve().parent / "build_fw190d_skin.py"),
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
    scene["display_name"] = "Focke-Wulf Fw 190 D-9"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at cockpit eye (4.35 m aft of spinner tip)"
    scene["model_variant"] = (
        "Fw 190 D-9 (Red 1, W.Nr. 600424, JV 44 Platzschutzstaffel, May 1945, CC0 mgg8 base)"
    )

    bpy.context.preferences.filepaths.save_version = 0
    from fix_flap_protrusions import repair_scene as repair_flap_protrusions  # noqa: E402
    repair_flap_protrusions(ID)
    blend_path = str(source_dir / f"{ID}.blend")
    close_skin()  # spec 0119: nothing see-through where the game culls back faces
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


if __name__ == "__main__":
    main()
