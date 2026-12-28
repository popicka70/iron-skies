"""Build the photoreal Hawker Typhoon Mk Ib exterior solely from the CC BY 4.0 3D base mesh.

Reproducible pipeline (3D-model driven — no blueprint/card tracing):
  1. Imports the CC BY 4.0 Hawker 3D base mesh by `manilov.ap`
     (`art/reference-models/tempest-manilov/source/tempest.zip` -> `tempest.WRL`),
     strips all third-party VRML materials/textures and pilot placeholder,
     transforms into the Iron Skies Blender frame (+Y nose, +X starboard, +Z up,
     origin at CoG), and adapts the fuselage, cowling, and sleek 3D teardrop
     bubble canopy (`kab_G_G01`) to the Hawker Typhoon Mk Ib datum (`12.674 m`
     span, `9.732 m` length, `THRUST_Z = -0.050 m`).
  2. Sculpts the fuselage cockpit opening cleanly around `typhoon-1b_cockpit.glb`
     (`Y in [-1.350, +0.550]`, `|X| <= 0.395`), preserves all compatibility
     constants/functions imported by `build_typhoon_cockpit.py` (`CANOPY_REAR_S`,
     `FUSELAGE_TOP`, `SILL_Z`, `WINDSCREEN_S`, `_y`, `canopy_profile`,
     `canopy_ring`), applies sharp-crease-preserving Catmull-Clark subdivision,
     and slices `FuselageFront` / `FuselageCenter` / `FuselageRear` with
     `DATA_TRANSFER` boundary normals.
  3. Builds authentic Hawker Typhoon Mk Ib geometry & contract nodes:
     - Bulbous Sky Type S `Spinner` + 4-blade de Havilland Hydromatic `Propeller`
       (4.27 m dia) with yellow tips and machined hub collar
     - Deep, muscular Napier Sabre IIA chin radiator bath ("the beard") with
       recessed intake throat, circular oil-cooler matrix, intake louver vanes,
       and articulated ventral `RadiatorFlap`
     - 12x Napier Sabre recessed side exhaust stubs (6 per side) in recessed
       troughs with darkened hollow bores
     - Thick-chord NACA 2219->2213 straight-tapered Typhoon wing (`12.674 m`
       span, 1 deg inner anhedral / 5.5 deg outer dihedral, sculpted wing-root
       fillets) + split hinged `FlapL/R` & `AileronL/R` (with trim tabs)
     - 4x prominent protruding 20 mm Hispano Mk II wing cannons with tapered
       aerodynamic fairing sleeves, exposed barrels, coiled recoil springs,
       hollow bores, and upper-wing breech blisters
     - Carved RAF Interior Grey-Green main wheel wells with wing-spar ribs,
       retract jacks, and brass hydraulic lines
     - Articulated wide-track (4.14 m) Dowty levered-suspension `GearMainL/R`,
       `GearOleoL/R`, `GearWheelL/R`, `GearDoorsL/R`, and retractable `GearTail` /
       `GearWheelTail` at exact `aircraft.json` runway heights (`Z = -2.30`, `-1.20`)
     - Standard Typhoon shorter rounded `TailplaneL/R` & `ElevatorL/R` (with
       trim tabs) and Typhoon vertical `Fin` + horn-balanced `Rudder` (without
       the Tempest dorsal strake)
     - Sleek low-profile 3D teardrop bubble `Canopy` + `CanopyHood`
       (`CanopyHoodGlass` + `CanopyHoodFrame` + armour headrest + mirror)
       derived from `kab_G_G01` (`~0.46 m` above cockpit sill) aligned strictly
       to `typhoon-1b_cockpit.glb`, plus `CanopyFrameLegacy` with seated 1944
       RAF Typhoon pilot figure
     - Wingtip/tail nav lights, pitot probe, dorsal aerial + wire, ventral IFF
       bayonet aerial, fuel filler caps, and subtle underwing store mount pads.
  4. Packs all `airframe` surfaces into a single 4K UV atlas, bakes 2K Cycles AO
     and 4K world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`), and
     synthesizes 100% original 4K PBR maps (`typhoon_paint_albedo.png`,
     `typhoon_camo_normal.png`, `typhoon_camo_orm.png`, `typhoon_camo_ao.png`)
     via `build_typhoon_skin.py` (Protected ADR-0015).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_typhoon.py

Fast geometry-only test (skips 4K texture bakes):
    AIRCRAFT_FAST=1 flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_typhoon.py

Outputs:
    game/assets/aircraft/typhoon-1b/model/typhoon-1b_lod0.glb
    art/aircraft/typhoon-1b/typhoon-1b.blend
"""

from __future__ import annotations

import gzip
import math
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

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
from hinged_surface import chord_fraction_hinge, rebuild_trailing_surface, trim_tab_pose  # noqa: E402
from aircraft_paint import (  # noqa: E402
    atlas_unwrap,
    bake_atlas_ao,
    textured_objects,
)

# ---------------------------------------------------------------------------
# Authoritative dimensions & frame constants
# ---------------------------------------------------------------------------

ID = "typhoon-1b"
SPAN = 12.674
SPAN_HALF = SPAN / 2.0
LENGTH = 9.732

# Raw manilov.ap tempest.WRL intermediate frame constants:
_T_SCALE_X = 12.50 / 12.4896
_T_SCALE_Y = 10.26 / 10.2580
_T_SHIFT_Y = 4.600 - 3.6016 * _T_SCALE_Y
_T_SHIFT_Z = -2.451

# Typhoon Mk Ib datum (Blender frame: +X right, +Y nose, +Z up, origin at sim CoG):
SPINNER_TIP_Y = 4.400
THRUST_Z = -0.050
SPINNER_BACK_S = 0.62
PROP_S = 0.38
PROP_Y = SPINNER_TIP_Y - PROP_S  # +4.020
PROP_RADIUS = 2.135              # 4.27 m de Havilland 4-blade
WINDSCREEN_S = 3.19              # Y = +1.210 (EK427 bubble canopy)
CANOPY_REAR_S = 5.06             # Y = -0.660 (EK427 bubble canopy)

# Fuselage cutaway slice planes enclosing typhoon-1b_cockpit.glb (Y in [-0.660, +1.240])
# Keep FUSELAGE_CUT_FRONT_Y < 1.250 so Stage 2 gear.toml FuselageFront clean box stays intact.
FUSELAGE_CUT_FRONT_Y = 1.245
FUSELAGE_CUT_REAR_Y = -0.710

# Wing constants (thick NACA 2219->2213, 1 deg inner anhedral, 5.5 deg outer dihedral)
WING_ROOT_Z = THRUST_Z - 0.480   # -0.530
WING_KNEE_X = 2.070
WING_INNER_ANHEDRAL = math.radians(1.0)
WING_DIHEDRAL = math.radians(5.5)
WING_ROOT_THICKNESS = 0.195
WING_TIP_THICKNESS = 0.120
WING_CAMBER = 0.020

# Tailplane constants (shorter rounded Typhoon horizontal tail, EK427/ZO-Z z = +0.110)
TAIL_Z = THRUST_Z + 0.160        # +0.110
TAIL_SPAN_HALF = 1.980
TAIL_THICKNESS = 0.100

# Wide-track (4.14 m) Dowty levered main gear & retractable tailwheel runway heights
# matching aircraft.json (Z_bottom = -2.30 main at |X|=2.07, -1.20 tail at Y=-4.50).
MAIN_WHEEL_POS = (2.070, 2.180, -1.940)  # R=0.360 -> Z_bottom = -2.300 m
MAIN_WHEEL_RADIUS = 0.360
MAIN_WHEEL_WIDTH = 0.220
TAIL_WHEEL_POS = (0.000, -4.500, -1.040)  # R=0.160 -> Z_bottom = -1.200 m
TAIL_WHEEL_RADIUS = 0.160
TAIL_WHEEL_WIDTH = 0.100

# ---------------------------------------------------------------------------
# Compatibility exports for build_typhoon_cockpit.py (3D-model derived, no blueprint)
# ---------------------------------------------------------------------------

SILL_Z = 0.455

# Fuselage spine top (metres in model frame) matching EK427 / ZO-Z at THRUST_Z = -0.050
_FUSELAGE_TOP_POINTS = [
    (0.62, 0.370),
    (1.40, 0.495),
    (2.40, 0.545),
    (2.90, 0.550),
    (3.19, 0.548),  # windscreen foot Y = +1.210
    (3.51, 0.460),  # windscreen bow Y = +0.890
    (3.90, 0.450),  # cockpit mid Y = +0.500
    (5.06, 0.478),  # canopy rear Y = -0.660
    (5.90, 0.455),  # Y = -1.500
    (6.90, 0.390),  # Y = -2.500
    (7.90, 0.315),  # Y = -3.500
    (9.30, 0.250),
]

# Sleek low-profile teardrop canopy (~190 mm headroom over eye 0.660 m) matching EK427 & CL1176.
CANOPY_TOP_POINTS = [
    (3.19, 0.592),  # y = +1.210 (windscreen foot)
    (3.51, 0.834),  # y = +0.890 (windscreen bow; rake = 54.1 deg exact)
    (3.60, 0.836),  # y = +0.800 (EK427 0.820)
    (3.90, 0.850),  # y = +0.500 (peak, ~190 mm above eye +0.660)
    (4.20, 0.825),  # y = +0.200
    (4.50, 0.750),  # y = -0.100
    (4.80, 0.630),  # y = -0.400
    (5.06, 0.490),  # y = -0.660 (rear taper onto spine)
]

CANOPY_WIDTH_POINTS = [
    (3.19, 0.285),
    (3.51, 0.355),
    (3.60, 0.365),
    (3.90, 0.375),
    (4.20, 0.368),
    (4.50, 0.345),
    (4.80, 0.265),
    (5.06, 0.160),
]


def canopy_base_z(y: float) -> float:
    """Typhoon bubble hood & windscreen sill Z (0.460 at bow +0.890, 0.435 at rear -0.660, 0.545 at foot +1.210)."""
    if y >= 0.890:
        t = max(0.0, min(1.0, (y - 0.890) / (1.210 - 0.890)))
        return 0.460 + 0.085 * (t ** 1.15)
    t = max(0.0, min(1.0, (y - (-0.660)) / (0.890 - (-0.660))))
    return 0.435 + 0.025 * t


def _y(s: float) -> float:
    """Model Y of a station measured aft of the spinner tip."""
    return SPINNER_TIP_Y - s


def _z(rel: float) -> float:
    """Model Z of a height measured from the thrust line."""
    return THRUST_Z + rel


def _interp(points, s: float) -> float:
    if s <= points[0][0]:
        return points[0][1]
    if s >= points[-1][0]:
        return points[-1][1]
    for (s0, v0), (s1, v1) in zip(points, points[1:]):
        if s0 <= s <= s1:
            return v0 + (v1 - v0) * (s - s0) / (s1 - s0)
    raise AssertionError("unreachable")


def FUSELAGE_TOP(y: float) -> float:
    return _interp(_FUSELAGE_TOP_POINTS, SPINNER_TIP_Y - y)


def canopy_ring(y: float, width: float, top: float, base: float, count: int = 25, exponent: float = 2.1):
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
    s = SPINNER_TIP_Y - y
    width = _interp(CANOPY_WIDTH_POINTS, s)
    top = _interp(CANOPY_TOP_POINTS, s)
    top = max(top, FUSELAGE_TOP(y) + 0.03)
    return width, top


# ---------------------------------------------------------------------------
# VRML 2.0 Importer & Tempest->Typhoon Datum Mapper (CC BY 4.0 manilov.ap)
# ---------------------------------------------------------------------------


def _parse_vrml_shapes(zip_path: str) -> dict[str, list[dict]]:
    """Decompress tempest.WRL in memory and parse VRML Transform/Shape nodes (including kab_G_G01 canopy)."""
    with zipfile.ZipFile(zip_path, "r") as zf:
        raw_bytes = zf.read("tempest.WRL")
    if raw_bytes[:2] == b"\x1f\x8b":
        raw_bytes = gzip.decompress(raw_bytes)
    text = raw_bytes.decode("utf-8", errors="replace")

    tokens = re.findall(r'"[^"]*"|\#[^\n]*|[{}\[\],]|[^\s{}\[\],]+', text)
    tokens = [t for t in tokens if not t.startswith("#")]
    idx = 0
    n = len(tokens)
    defs: dict[str, dict] = {}
    num_re = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$")

    def parse_node():
        nonlocal idx
        def_name = None
        if tokens[idx] == "DEF":
            def_name = tokens[idx + 1]
            idx += 2
        elif tokens[idx] == "USE":
            name = tokens[idx + 1]
            idx += 2
            return {"type": "USE", "name": name, "ref": defs.get(name)}
        ntype = tokens[idx]
        idx += 1
        assert tokens[idx] == "{", f"Expected '{{' in {ntype}"
        idx += 1
        node: dict = {"type": ntype, "def": def_name}
        while tokens[idx] != "}":
            key = tokens[idx]
            idx += 1
            node[key] = parse_val()
        idx += 1
        if def_name:
            defs[def_name] = node
        return node

    def parse_val():
        nonlocal idx
        t = tokens[idx]
        if t == "[":
            idx += 1
            arr = []
            while tokens[idx] != "]":
                if tokens[idx] == ",":
                    idx += 1
                    continue
                if tokens[idx] in ("DEF", "USE") or (idx + 1 < n and tokens[idx + 1] == "{"):
                    arr.append(parse_node())
                else:
                    arr.append(tokens[idx])
                    idx += 1
            idx += 1
            return arr
        if t in ("DEF", "USE") or (idx + 1 < n and tokens[idx + 1] == "{"):
            return parse_node()
        vals = [t]
        idx += 1
        while idx < n and tokens[idx] not in ("}", "]", "{", "["):
            nxt = tokens[idx]
            if nxt == ",":
                idx += 1
                continue
            if num_re.match(nxt):
                vals.append(nxt)
                idx += 1
            else:
                break
        return vals if len(vals) > 1 else vals[0]

    roots = []
    while idx < n:
        roots.append(parse_node())

    def aa_matrix(vals) -> Matrix:
        ax = Vector((float(vals[0]), float(vals[1]), float(vals[2])))
        ang = float(vals[3])
        if ax.length < 1e-9 or abs(ang) < 1e-9:
            return Matrix.Identity(4)
        return Matrix.Rotation(ang, 4, ax.normalized())

    def transform_matrix(node: dict) -> Matrix:
        T = [float(x) for x in node.get("translation", [0, 0, 0])]
        C = [float(x) for x in node.get("center", [0, 0, 0])]
        R = node.get("rotation", [0, 0, 1, 0])
        SO = node.get("scaleOrientation", [0, 0, 1, 0])
        S = [float(x) for x in node.get("scale", [1, 1, 1])]
        return (
            Matrix.Translation(T)
            @ Matrix.Translation(C)
            @ aa_matrix(R)
            @ aa_matrix(SO)
            @ Matrix.Diagonal((S[0], S[1], S[2], 1.0))
            @ aa_matrix(SO).inverted()
            @ Matrix.Translation(-Vector(C))
        )

    def to_iron_tempest(v: Vector) -> Vector:
        return Vector((-v.x * _T_SCALE_X, v.z * _T_SCALE_Y + _T_SHIFT_Y, v.y + _T_SHIFT_Z))

    shapes: dict[str, list[dict]] = {}

    def walk(node, mat: Matrix, prefix: str = "") -> None:
        if not isinstance(node, dict):
            return
        t = node.get("type")
        d = node.get("def") or ""
        if t == "Transform":
            m2 = mat @ transform_matrix(node)
            name = f"{prefix}/{d}" if prefix else d
            for ch in node.get("children", []):
                walk(ch, m2, name)
        elif t == "Shape":
            if prefix.startswith("pilot"):
                return
            geom = node.get("geometry")
            if isinstance(geom, dict) and geom.get("type") == "IndexedFaceSet":
                coord = geom.get("coord", {})
                if coord.get("type") == "USE":
                    coord = coord.get("ref", {})
                pts_raw = coord.get("point", [])
                pts = [
                    to_iron_tempest(mat @ Vector((float(pts_raw[k]), float(pts_raw[k + 1]), float(pts_raw[k + 2]))))
                    for k in range(0, len(pts_raw), 3)
                ]
                ci = geom.get("coordIndex", [])
                faces: list[tuple[int, ...]] = []
                cur: list[int] = []
                for v in ci:
                    vi = int(v)
                    if vi == -1:
                        if len(cur) >= 3:
                            faces.append(tuple(cur))
                        cur = []
                    else:
                        cur.append(vi)
                if faces and pts:
                    shapes.setdefault(prefix, []).append({"verts": pts, "faces": faces})
        elif t == "Group":
            for ch in node.get("children", []):
                walk(ch, mat, prefix)

    for r in roots:
        walk(r, Matrix.Identity(4))
    return shapes


def _sync_canopy_profile_from_vrml(shapes: dict[str, list[dict]]) -> None:
    """Preserve calibrated Typhoon Mk Ib bubble-canopy envelope without VRML z-offset inflation."""
    # Spec 0056: tempest.WRL kab_G_G01 sits +70 mm taller than the Typhoon Mk Ib sill/eye datum,
    # so CANOPY_TOP_POINTS / CANOPY_WIDTH_POINTS directly author the ~186 mm headroom teardrop hood.
    return


def _map_y_to_typhoon(yt: float) -> float:
    """Piecewise-smooth map from Tempest Y to Typhoon Mk Ib Y (removes Tempest 21-in nose tank plug)."""
    if yt >= 0.780:
        return 1.210 + (yt - 0.780) * (3.780 - 1.210) / (3.926 - 0.780)
    if yt >= -1.050:
        return -0.660 + (yt - (-1.050)) * (1.210 - (-0.660)) / (0.780 - (-1.050))
    return -4.880 + (yt - (-5.018)) * (-0.660 - (-4.880)) / (-1.050 - (-5.018))


def _map_fuse_to_typhoon(v: Vector) -> Vector:
    """Transform Tempest fuselage vertex into Typhoon Mk Ib datum (THRUST_Z = -0.050)."""
    return Vector((v.x, _map_y_to_typhoon(v.y), THRUST_Z + v.z))


def _map_exhaust_to_typhoon(v: Vector) -> Vector:
    """Map Sabre exhaust bank to authentic Typhoon station (y in [2.25, 3.35], z centered at -0.070)."""
    y_ex = 0.550 + (v.y - 0.780) * (3.780 - 0.550) / (3.926 - 0.780)
    return Vector((v.x, y_ex, THRUST_Z + v.z + 0.015))


# ---------------------------------------------------------------------------
# Mesh / hierarchy helpers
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


def clean_tube(name: str, points, radius: float, collection: bpy.types.Collection, mat, resolution: int = 1) -> bpy.types.Object:
    bpy.ops.object.select_all(action="DESELECT")
    return tube_from_points(name, points, radius, collection, mat, resolution=resolution)


def set_part_tag(obj: bpy.types.Object, tag_id: int) -> None:
    """Tag every loop corner with `part_tag` (R = tag_id/10, G = 1) for 4K skin synthesis."""
    attr = obj.data.color_attributes.get("part_tag")
    if attr is None:
        attr = obj.data.color_attributes.new(name="part_tag", type="FLOAT_COLOR", domain="CORNER")
    val = tag_id / 10.0
    n = len(attr.data)
    attr.data.foreach_set("color", [val, 1.0, 0.0, 1.0] * n)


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


def _surface_z(bvh: BVHTree, x: float, y: float, z_lo_fb: float = -0.76, z_hi_fb: float = -0.30) -> tuple[float, float]:
    h_lo, _, _, _ = bvh.ray_cast(Vector((x, y, -2.5)), Vector((0.0, 0.0, 1.0)), 4.0)
    h_hi, _, _, _ = bvh.ray_cast(Vector((x, y, 2.0)), Vector((0.0, 0.0, -1.0)), 4.0)
    return (h_lo.z if h_lo is not None else z_lo_fb, h_hi.z if h_hi is not None else z_hi_fb)


def build_mesh_obj(
    name: str,
    verts: list[Vector] | list[tuple[float, float, float]],
    faces: list[tuple[int, ...]],
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
    pivot: Vector | None = None,
    subsurf_levels: int = 0,
    crease_angle_deg: float = 36.0,
    decimate_ratio: float | None = None,
    split_angle_deg: float = 38.0,
    recalc_normals: bool = True,
    smooth: bool = True,
) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name)
    if pivot is not None:
        verts_local = [Vector(v) - pivot for v in verts]
    else:
        verts_local = [Vector(v) for v in verts]
    mesh.from_pydata(verts_local, [], faces)

    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0004)
    if recalc_normals:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if subsurf_levels > 0:
        crease_layer = bm.edges.layers.float.new("crease_edge")
        thresh = math.radians(crease_angle_deg)
        for e in bm.edges:
            if not e.is_manifold or e.calc_face_angle(0.0) > thresh:
                e[crease_layer] = 0.90
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    if pivot is not None:
        obj.location = pivot
    if mat is not None:
        obj.data.materials.append(mat)
    if smooth:
        for p in obj.data.polygons:
            p.use_smooth = True

    if subsurf_levels > 0:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        sub = obj.modifiers.new("Subsurf", "SUBSURF")
        sub.levels = subsurf_levels
        sub.render_levels = subsurf_levels
        sub.use_creases = True
        bpy.ops.object.modifier_apply(modifier=sub.name)

    if decimate_ratio is not None and decimate_ratio < 0.999:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        mod = obj.modifiers.new("Decimate", "DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = decimate_ratio
        mod.use_collapse_triangulate = False
        bpy.ops.object.modifier_apply(modifier=mod.name)

    if smooth and split_angle_deg < 179.0:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        es = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        es.use_edge_angle = True
        es.split_angle = math.radians(split_angle_deg)
        es.use_edge_sharp = False
        bpy.ops.object.modifier_apply(modifier=es.name)

    return obj


def fit_leading_edge_pivot(obj: bpy.types.Object) -> Vector:
    verts = [obj.matrix_world @ v.co for v in obj.data.vertices]
    xs = sorted(v.x for v in verts)
    x_mid = 0.5 * (xs[0] + xs[-1])
    y_le = max(v.y for v in verts)
    zs = [v.z for v in verts if v.y >= y_le - 0.14]
    z_mid = sum(zs) / max(1, len(zs))
    return Vector((x_mid, y_le - 0.03, z_mid))


# ---------------------------------------------------------------------------
# Materials
# ---------------------------------------------------------------------------


def create_materials(texture_dir: str) -> dict[str, bpy.types.Material]:
    paint_path = os.path.join(texture_dir, "typhoon_paint_albedo.png")
    normal_path = os.path.join(texture_dir, "typhoon_camo_normal.png")
    orm_path = os.path.join(texture_dir, "typhoon_camo_orm.png")

    for path, rgba in (
        (paint_path, [0.35, 0.38, 0.36, 1.0]),
        (normal_path, [0.5, 0.5, 1.0, 1.0]),
        (orm_path, [1.0, 0.50, 0.03, 1.0]),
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
        "hot_steel": material("hot_steel", (0.115, 0.078, 0.066), roughness=0.46, metallic=0.82),
        "exhaust_bore": material("exhaust_bore", (0.008, 0.008, 0.009), roughness=0.95, metallic=0.0),
        "gun_metal": material("gun_metal", (0.062, 0.066, 0.072), roughness=0.35, metallic=0.84),
        "prop_blade": material("prop_blade", (0.022, 0.026, 0.024), roughness=0.38, metallic=0.14),
        "yellow_tip": material("yellow_tip", (0.76, 0.58, 0.14), roughness=0.42, metallic=0.04),
        "metal_strut": material("metal_strut", (0.155, 0.160, 0.140), roughness=0.45, metallic=0.38),
        "metal_hub": material("metal_hub", (0.125, 0.130, 0.135), roughness=0.38, metallic=0.68),
        "chrome": material("chrome", (0.78, 0.80, 0.82), roughness=0.12, metallic=0.96),
        "tyre": material("tyre", (0.032, 0.031, 0.030), roughness=0.86, metallic=0.0),
        "wheel_well": material("wheel_well", (0.125, 0.130, 0.105), roughness=0.68, metallic=0.14, double_sided=True),
        "wheel_well_rib": material("wheel_well_rib", (0.165, 0.170, 0.140), roughness=0.56, metallic=0.30, double_sided=True),
        "hydraulic_brass": material("hydraulic_brass", (0.36, 0.21, 0.075), roughness=0.38, metallic=0.78),
        "dark": material("dark", (0.032, 0.034, 0.036), roughness=0.68, metallic=0.20),
        "glass": material("glass", (0.48, 0.60, 0.62), roughness=0.05, metallic=0.06, alpha=0.15, double_sided=True),
        "port_lens": material("port_lens", (0.42, 0.014, 0.010), roughness=0.12, metallic=0.15),
        "starboard_lens": material("starboard_lens", (0.012, 0.28, 0.095), roughness=0.12, metallic=0.15),
        "tail_lens": material("tail_lens", (0.85, 0.84, 0.78), roughness=0.12, metallic=0.10),
        "interior": material("interior", (0.078, 0.088, 0.070), roughness=0.76, metallic=0.06),
        "cockpit_dark": material("cockpit_dark", (0.018, 0.019, 0.018), roughness=0.78, metallic=0.08),
        "leather": material("leather", (0.075, 0.032, 0.018), roughness=0.66, metallic=0.02),
        "harness": material("harness", (0.22, 0.19, 0.11), roughness=0.90, metallic=0.0),
        "pilot_suit": material("pilot_suit", (0.082, 0.095, 0.115), roughness=0.86, metallic=0.0),
        "pilot_mae_west": material("pilot_mae_west", (0.58, 0.44, 0.12), roughness=0.76, metallic=0.0),
        "pilot_skin": material("pilot_skin", (0.42, 0.27, 0.20), roughness=0.62, metallic=0.0),
        "pilot_scarf": material("pilot_scarf", (0.68, 0.66, 0.58), roughness=0.72, metallic=0.0),
        "gauge_face": material("gauge_face", (0.32, 0.32, 0.30), roughness=0.55, metallic=0.05),
        "needle": material("needle", (0.82, 0.82, 0.76), roughness=0.45, metallic=0.10),
    }


# ---------------------------------------------------------------------------
# Fuselage sculpting & slicing around typhoon-1b_cockpit.glb
# ---------------------------------------------------------------------------


def build_and_slice_fuselage(
    fuse_shape: dict,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[bpy.types.Object, bpy.types.Object, bpy.types.Object]:
    """Adapt Manilov's Hawker fuselage to Typhoon Mk Ib datum around typhoon-1b_cockpit.glb."""
    ty_verts = [_map_fuse_to_typhoon(v) for v in fuse_shape["verts"]]
    raw_obj = build_mesh_obj(
        "FuselageRaw", ty_verts, fuse_shape["faces"],
        exterior, mats["airframe"], subsurf_levels=0, split_angle_deg=180.0,
    )

    bm = bmesh.new()
    bm.from_mesh(raw_obj.data)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    # 1. Remove Manilov's sunken cockpit tray AND flat nose cap
    drop_raw = []
    for f in bm.faces:
        c = f.calc_center_median()
        if abs(c.x) < 0.315 and 0.32 <= c.y <= 1.28 and c.z < 0.58 and not (c.y > 1.22 and c.z > 0.50):
            drop_raw.append(f)
        elif abs(c.x) < 0.32 and 0.32 <= c.y <= 1.24 and -0.05 <= c.z <= 0.52:
            drop_raw.append(f)
        elif c.y > 3.74 and f.normal.y > 0.65:
            drop_raw.append(f)
    if drop_raw:
        bmesh.ops.delete(bm, geom=drop_raw, context="FACES")

    # 2. Extend nose lip inside spinner backplate, flare cockpit flanks around moved CockpitStructure,
    #    and match EK427 / ZO-Z / FM 30-30 rear monocoque spine, belly & plan half-width.
    def _smooth(u: float) -> float:
        u = max(0.0, min(1.0, u))
        return u * u * (3.0 - 2.0 * u)

    for v in bm.verts:
        p = v.co
        if p.y > 3.30:
            p.y += 0.020 * min(1.0, (p.y - 3.30) / 0.48)
        # Cockpit flank clearance around shifted CockpitStructure (Y in [-0.660, +1.210])
        if -0.86 <= p.y <= 1.56 and -0.25 <= p.z <= 0.62 and abs(p.x) > 0.16:
            wy = (
                0.5 * (1.0 - math.cos(math.pi * min(1.0, max(0.0, (p.y + 0.86) / 0.36))))
                if p.y < -0.50
                else (
                    0.5 * (1.0 - math.cos(math.pi * min(1.0, max(0.0, (1.56 - p.y) / 0.34))))
                    if p.y > 1.22
                    else 1.0
                )
            )
            wz = min(1.0, max(0.0, (p.z + 0.25) / 0.25))
            sx = 1.0 if p.x >= 0.0 else -1.0
            p.x += sx * 0.072 * wy * wz
        # Smoothly tuck forward cowl crest near y=+1.50 to match EK427/FM30 (+0.550)
        if 1.15 <= p.y <= 2.15 and p.z > 0.20:
            wy_cw = _smooth((p.y - 1.15) / 0.25) * _smooth((2.15 - p.y) / 0.55)
            wz_cw = _smooth((p.z - 0.20) / 0.25)
            p.z -= 0.028 * wy_cw * wz_cw
        # Smoothly match rear monocoque spine height (EK427/ZO-Z: -1.00:+0.475 .. -3.50:+0.315)
        if -4.40 <= p.y <= -0.50 and p.z > -0.05:
            wy_top = _smooth((-0.50 - p.y) / 0.45) * _smooth((p.y + 4.40) / 0.65)
            wz_top = _smooth((p.z + 0.05) / 0.35)
            p.z -= 0.082 * wy_top * wz_top
        # Match rear monocoque plan half-widths (FM 30-30: -1.50:0.395, -2.50:0.325, -3.50:0.256)
        if -4.00 <= p.y <= -0.60:
            wy_w = _smooth((-0.60 - p.y) / 0.55) * _smooth((p.y + 4.00) / 0.70)
            p.x *= 1.0 - 0.025 * wy_w
        # Smoothly match rear fuselage belly depth (-0.50:-0.905 .. -4.00:-0.550)
        if -4.65 <= p.y <= -0.10 and p.z < -0.15:
            wy_bf = _smooth((-0.10 - p.y) / 0.40) * _smooth((p.y + 4.65) / 0.45)
            wz_bf = _smooth((-0.15 - p.z) / 0.35)
            p.z -= 0.060 * wy_bf * wz_bf

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(raw_obj.data)
    bm.free()
    raw_obj.data.update()

    # Subdivide with sharp creases on nose lip & tail ventral ridge
    bm2 = bmesh.new()
    bm2.from_mesh(raw_obj.data)
    crease_layer = bm2.edges.layers.float.new("crease_edge")
    for e in bm2.edges:
        mid = 0.5 * (e.verts[0].co + e.verts[1].co)
        if not e.is_manifold or e.calc_face_angle(0.0) > math.radians(38.0) or mid.y < -3.4:
            e[crease_layer] = 0.90
    bm2.to_mesh(raw_obj.data)
    bm2.free()

    bpy.ops.object.select_all(action="DESELECT")
    raw_obj.select_set(True)
    bpy.context.view_layer.objects.active = raw_obj
    sub = raw_obj.modifiers.new("Subsurf", "SUBSURF")
    sub.levels = 1
    sub.render_levels = 1
    sub.use_creases = True
    bpy.ops.object.modifier_apply(modifier=sub.name)

    def cut_half_width(yq: float) -> float:
        w, _ = canopy_profile(min(1.210, max(-0.660, yq)))
        return max(0.165, w + 0.008)

    bm3 = bmesh.new()
    bm3.from_mesh(raw_obj.data)
    for y_p in (-0.660, 0.270, 0.720, 1.210):
        c_geom = [
            f for f in bm3.faces
            if abs(f.calc_center_median().y - y_p) < 0.45 and f.calc_center_median().z > 0.30
        ]
        if c_geom:
            sv = list({v for f in c_geom for v in f.verts})
            se = list({e for f in c_geom for e in f.edges})
            bmesh.ops.bisect_plane(bm3, geom=sv + se + c_geom, plane_co=(0.0, y_p, 0.0), plane_no=(0.0, 1.0, 0.0))

    # Forward tapered rails Y in [0.72, 1.21] from (sx*0.380, 0.72) to (sx*0.293, 1.21)
    for sx in (-1.0, 1.0):
        c_geom = [
            f for f in bm3.faces
            if 0.67 <= f.calc_center_median().y <= 1.28 and f.calc_center_median().z > 0.32
        ]
        if c_geom:
            sv = list({v for f in c_geom for v in f.verts})
            se = list({e for f in c_geom for e in f.edges})
            n_vec = Vector((0.490, sx * 0.087, 0.0)).normalized()
            bmesh.ops.bisect_plane(bm3, geom=sv + se + c_geom, plane_co=(sx * 0.380, 0.720, 0.0), plane_no=n_vec)

    # Mid straight rails Y in [0.27, 0.72] at X = +-0.382
    for sx in (-1.0, 1.0):
        c_geom = [
            f for f in bm3.faces
            if 0.22 <= f.calc_center_median().y <= 0.77 and f.calc_center_median().z > 0.32
        ]
        if c_geom:
            sv = list({v for f in c_geom for v in f.verts})
            se = list({e for f in c_geom for e in f.edges})
            bmesh.ops.bisect_plane(bm3, geom=sv + se + c_geom, plane_co=(sx * 0.382, 0.720, 0.0), plane_no=(1.0, 0.0, 0.0))

    # Aft tapered rails Y in [-0.66, 0.27] from (sx*0.168, -0.66) to (sx*0.382, 0.27)
    for sx in (-1.0, 1.0):
        c_geom = [
            f for f in bm3.faces
            if -0.73 <= f.calc_center_median().y <= 0.32 and f.calc_center_median().z > 0.32
        ]
        if c_geom:
            sv = list({v for f in c_geom for v in f.verts})
            se = list({e for f in c_geom for e in f.edges})
            n_vec = Vector((0.930, -sx * 0.214, 0.0)).normalized()
            bmesh.ops.bisect_plane(bm3, geom=sv + se + c_geom, plane_co=(sx * 0.382, 0.270, 0.0), plane_no=n_vec)

    bm3.faces.ensure_lookup_table()
    open_faces = [
        f for f in bm3.faces
        if -0.660 <= f.calc_center_median().y <= 1.210
        and abs(f.calc_center_median().x) < cut_half_width(f.calc_center_median().y)
        and f.calc_center_median().z > 0.36
    ]
    open_faces.extend([
        f for f in bm3.faces
        if f not in open_faces
        and abs(f.calc_center_median().x) < cut_half_width(f.calc_center_median().y)
        and -0.40 <= f.calc_center_median().y <= 1.21
        and -0.05 <= f.calc_center_median().z <= 0.48
        and abs(f.normal.x) < 0.60
    ])
    if open_faces:
        bmesh.ops.delete(bm3, geom=open_faces, context="FACES")
    bmesh.ops.recalc_face_normals(bm3, faces=bm3.faces)
    bm3.to_mesh(raw_obj.data)
    bm3.free()
    raw_obj.data.update()

    # Build flush upper Sabre cowling bridge (Y in [1.185, 1.485]) + raised sill collar (Y in [-0.665, +1.215]) + rear shelf
    bvh_fus = make_bvh([raw_obj])

    def flank_xz(side_s: float, y_q: float) -> tuple[float, float]:
        cw = cut_half_width(y_q)
        for dx in (0.010, 0.035, 0.065):
            hit, _, _, _ = bvh_fus.ray_cast(Vector((side_s * (cw + dx), y_q, 1.20)), Vector((0.0, 0.0, -1.0)), 1.4)
            if hit is not None and hit.z > 0.30:
                return hit.x, hit.z
        loc, _, _, _ = bvh_fus.find_nearest(Vector((side_s * (cw + 0.01), y_q, 0.46)), 0.35)
        if loc is not None and loc.z > 0.30:
            return loc.x, loc.z
        return side_s * cw, 0.45

    def top_z_at(x_q: float, y_q: float, fallback: float) -> float:
        hit, _, _, _ = bvh_fus.ray_cast(Vector((x_q, y_q, 1.30)), Vector((0.0, 0.0, -1.0)), 1.5)
        if hit is not None and hit.z > 0.25:
            return hit.z
        return fallback

    cowl_rings = []
    for k in range(7):
        t_c = k / 6.0
        yk = 1.185 + (1.485 - 1.185) * t_c
        z_top_nom = 0.550 + 0.004 * t_c
        xl, zl = flank_xz(-1.0, yk)
        xr, zr = flank_xz(1.0, yk)
        ring = []
        for j in range(13):
            u = -1.0 + 2.0 * j / 12.0
            x_j = xl + (xr - xl) * (j / 12.0)
            z_edge = zl if u < 0 else zr
            z_nom = (z_edge - 0.002) + (z_top_nom - z_edge) * ((1.0 - u * u) ** 0.78)
            z_raw = top_z_at(x_j, yk, z_nom)
            if yk >= 1.212:
                z_j = min(z_nom, z_raw - 0.001) if z_raw != z_nom else z_nom
            else:
                z_j = z_nom
            ring.append((x_j, yk, z_j))
        cowl_rings.append(ring)
    c_verts = [v for r in cowl_rings for v in r]
    c_faces = [
        (i * 13 + j, (i + 1) * 13 + j, (i + 1) * 13 + j + 1, i * 13 + j + 1)
        for i in range(len(cowl_rings) - 1)
        for j in range(12)
    ]
    skirt_parts = [mesh_object("CowlUpperBridge", c_verts, c_faces, exterior, mats["airframe"], smooth=True)]

    for side in (-1.0, 1.0):
        pts_in = []
        pts_out = []
        for k in range(21):
            yk = -0.665 + (1.210 - (-0.665)) * k / 20.0
            wk, _ = canopy_profile(yk)
            zk_sill = canopy_base_z(yk)
            x_rail = wk
            z_rail = zk_sill
            x_fl, z_fl = flank_xz(side, min(max(yk, -0.65), 1.20))
            pts_in.append((side * max(0.145, x_rail - 0.006), yk, z_rail + 0.001))
            pts_out.append((x_fl + side * 0.015, yk, min(z_fl - 0.016, z_rail - 0.016)))
        sv = pts_in + pts_out
        n_k = len(pts_in)
        sf = []
        for k in range(n_k - 1):
            q = (k, k + 1, n_k + k + 1, n_k + k)
            sf.append(q if side > 0 else q[::-1])
        skirt_parts.append(mesh_object(f"SillSkirt_{side:+.0f}", sv, sf, exterior, mats["airframe"], smooth=True))

    rear_rings = []
    for k in range(5):
        t_r = k / 4.0
        yk = -0.645 - 0.090 * t_r
        xl, zl = flank_xz(-1.0, max(yk, -0.658))
        xr, zr = flank_xz(1.0, max(yk, -0.658))
        ring = []
        for j in range(13):
            u = -1.0 + 2.0 * j / 12.0
            x_j = xl + (xr - xl) * (j / 12.0)
            z_edge = (zl if u < 0 else zr) - 0.002
            z_nom = z_edge + (0.486 - 0.008 * t_r - z_edge) * ((1.0 - u * u) ** 0.72)
            z_raw = top_z_at(x_j, yk, z_nom)
            if yk <= -0.662:
                z_j = min(z_nom, z_raw - 0.001) if z_raw != z_nom else z_nom
            else:
                z_j = z_nom
            ring.append((x_j, yk, z_j))
        rear_rings.append(ring)
    r_verts = [v for r in rear_rings for v in r]
    r_faces = [
        (i * 13 + j, i * 13 + j + 1, (i + 1) * 13 + j + 1, (i + 1) * 13 + j)
        for i in range(len(rear_rings) - 1)
        for j in range(12)
    ]
    skirt_parts.append(mesh_object("RearDeckBridge", r_verts, r_faces, exterior, mats["airframe"], smooth=True))
    raw_obj = join_meshes("FuselageIntact", [raw_obj] + skirt_parts, exterior)

    es = raw_obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    es.use_edge_angle = True
    es.split_angle = math.radians(42.0)
    bpy.ops.object.modifier_apply(modifier=es.name)
    set_part_tag(raw_obj, 0)

    def _cut_piece(name: str, keep_fn) -> bpy.types.Object:
        copy = raw_obj.copy()
        copy.data = raw_obj.data.copy()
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

        dt = copy.modifiers.new("FuseNormals", "DATA_TRANSFER")
        dt.object = raw_obj
        dt.use_loop_data = True
        dt.data_types_loops = {"CUSTOM_NORMAL"}
        dt.loop_mapping = "NEAREST_POLYNOR"
        bpy.context.view_layer.objects.active = copy
        bpy.ops.object.modifier_apply(modifier=dt.name)
        set_part_tag(copy, 0)
        return copy

    f_front = _cut_piece("FuselageFront", lambda y: y >= FUSELAGE_CUT_FRONT_Y)
    f_center = _cut_piece("FuselageCenter", lambda y: FUSELAGE_CUT_REAR_Y <= y <= FUSELAGE_CUT_FRONT_Y)
    f_rear = _cut_piece("FuselageRear", lambda y: y <= FUSELAGE_CUT_REAR_Y)
    bpy.data.objects.remove(raw_obj, do_unlink=True)
    return f_front, f_center, f_rear


# ---------------------------------------------------------------------------
# Bisect helper for hinged control surfaces (flaps, ailerons, elevators, rudder)
# ---------------------------------------------------------------------------


def _bisect_split(
    source_obj: bpy.types.Object,
    plane_co: Vector,
    plane_no: Vector,
    x_min: float,
    x_max: float,
    name: str,
    exterior: bpy.types.Collection,
    z_min: float = -10.0,
    z_max: float = 10.0,
) -> bpy.types.Object:
    """Slice trailing control surface out of source_obj along hinge plane, cap edges, and remove from source."""
    surf_obj = source_obj.copy()
    surf_obj.data = source_obj.data.copy()
    surf_obj.name = name
    exterior.objects.link(surf_obj)

    for obj, keep_aft in ((source_obj, False), (surf_obj, True)):
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bmesh.ops.bisect_plane(
            bm,
            geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
            plane_co=plane_co,
            plane_no=plane_no,
        )
        for x_bound in (x_min, x_max):
            if abs(x_bound) < 6.28:
                bmesh.ops.bisect_plane(
                    bm,
                    geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
                    plane_co=(x_bound, 0.0, 0.0),
                    plane_no=(1.0, 0.0, 0.0),
                )
        bm.faces.ensure_lookup_table()
        drop = []
        for f in bm.faces:
            c = f.calc_center_median()
            in_band = (x_min <= c.x <= x_max) and (z_min <= c.z <= z_max)
            aft_of_hinge = (c - plane_co).dot(plane_no) < 0.0
            if keep_aft:
                if not (in_band and aft_of_hinge):
                    drop.append(f)
            else:
                if in_band and aft_of_hinge:
                    drop.append(f)
        if drop:
            bmesh.ops.delete(bm, geom=drop, context="FACES")

        open_edges = [e for e in bm.edges if e.is_boundary]
        if open_edges:
            bmesh.ops.holes_fill(bm, edges=open_edges, sides=16)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()

    for poly in surf_obj.data.polygons:
        poly.use_smooth = True
    bpy.ops.object.select_all(action="DESELECT")
    surf_obj.select_set(True)
    bpy.context.view_layer.objects.active = surf_obj
    es = surf_obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    es.use_edge_angle = True
    es.split_angle = math.radians(34.0)
    bpy.ops.object.modifier_apply(modifier=es.name)
    return surf_obj


# ---------------------------------------------------------------------------
# Thick NACA 2219 Typhoon Wing, Wing-Root Fillets, Tailplane & Fin/Rudder
# ---------------------------------------------------------------------------


def typhoon_wing_planform(x: float) -> tuple[float, float, float, float]:
    """Return (x, chord, le_y, z_center) for the thick straight-tapered Typhoon wing."""
    ax = abs(x)
    if ax <= 0.52:
        le_y, te_y = 2.720, 0.100
    elif ax <= 5.92:
        u = (ax - 0.52) / (5.92 - 0.52)
        le_y = 2.720 - 0.360 * u
        te_y = 0.100 + 0.810 * u
    else:
        u = min(1.0, (ax - 5.92) / (SPAN_HALF - 5.92))
        f = math.sqrt(max(0.0, 1.0 - u * u))
        mid = 1.720
        le_y = mid + (2.360 - mid) * f
        te_y = mid + (0.910 - mid) * f
    chord = max(le_y - te_y, 0.008)
    if ax <= WING_KNEE_X:
        z = WING_ROOT_Z - math.tan(WING_INNER_ANHEDRAL) * ax
    else:
        z = (
            WING_ROOT_Z - math.tan(WING_INNER_ANHEDRAL) * WING_KNEE_X
            + math.tan(WING_DIHEDRAL) * (ax - WING_KNEE_X)
        )
    return x, chord, le_y, z


def typhoon_wing_thickness(x: float) -> float:
    t = min(1.0, abs(x) / SPAN_HALF)
    return WING_ROOT_THICKNESS + (WING_TIP_THICKNESS - WING_ROOT_THICKNESS) * t


def build_typhoon_wings_and_fillets(
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[bpy.types.Object, bpy.types.Object, list[bpy.types.Object]]:
    """Build thick-chord NACA 2219->2213 Typhoon WingL/WingR and sculpted wing-root fillets."""
    xs_pos = [
        0.38, 0.52, 0.72, 0.95, 1.18, 1.42, 1.68, 1.92, 2.07, 2.25, 2.45, 2.75,
        3.05, 3.38, 3.72, 4.05, 4.45, 4.85, 5.25, 5.60, 5.82, 5.92,
        6.02, 6.12, 6.21, 6.28, 6.32, 6.337,
    ]

    def _build_half(sign: float, name: str) -> bpy.types.Object:
        xs = [sign * x for x in xs_pos]
        if sign < 0:
            xs = list(reversed(xs))
        rings = []
        for x in xs:
            _, chord, le_y, z_c = typhoon_wing_planform(x)
            t_norm = min(1.0, abs(x) / SPAN_HALF)
            twist = math.radians(-1.5) * (t_norm ** 1.4)
            thick = typhoon_wing_thickness(x)
            ring = []
            for cx, cz in airfoil_loop(WING_CAMBER, 0.40, thick, count=28):
                dy = -cx * chord
                dz = cz * chord
                ring.append((
                    x,
                    le_y + dy * math.cos(twist) - dz * math.sin(twist),
                    z_c + dy * math.sin(twist) + dz * math.cos(twist),
                ))
            rings.append(ring)
        return loft(name, rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=180.0)

    wing_l = _build_half(-1.0, "WingL")
    wing_r = _build_half(1.0, "WingR")

    # Sculpted Typhoon wing-root fairing fillets bridging lower fuselage flanks to wing roots
    fillets = []
    for sign, sfx in ((-1.0, "L"), (1.0, "R")):
        f_rings = []
        for k in range(15):
            u = k / 14.0
            y_k = 2.75 - 2.75 * u  # 2.75 -> 0.00
            c_f = (2.72 - y_k) / 2.62
            _, yt, _ = naca_offset(WING_CAMBER, 0.40, WING_ROOT_THICKNESS, min(1.0, max(0.0, c_f)))
            z_wing_top = WING_ROOT_Z + (0.02 + yt) * 2.62
            z_wing_bot = WING_ROOT_Z + (0.02 - yt) * 2.62
            flare = 0.07 + 0.15 * math.sin(math.pi * min(1.0, max(0.0, c_f)))
            x_in = sign * 0.40
            x_out = sign * (0.55 + flare)
            pts = [
                (x_in, y_k, z_wing_top + 0.13),
                (sign * (0.47 + 0.35 * flare), y_k, z_wing_top + 0.05),
                (x_out, y_k, z_wing_top - 0.01),
                (x_out, y_k, z_wing_bot + 0.01),
                (sign * (0.47 + 0.35 * flare), y_k, z_wing_bot - 0.04),
                (x_in, y_k, z_wing_bot - 0.12),
            ]
            if sign < 0:
                pts = list(reversed(pts))
            f_rings.append(pts)
        fil = loft(f"WingFillet{sfx}", f_rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=38.0)
        set_part_tag(fil, 1)
        fillets.append(fil)

    return wing_l, wing_r, fillets


def typhoon_tail_edges(x: float) -> tuple[float, float]:
    """Shorter rounded Hawker Typhoon horizontal tailplane planform (3.96 m span)."""
    ax = abs(x)
    if ax <= 1.62:
        u = ax / 1.62
        le_y = -3.860 - 0.160 * u
        te_y = -4.820 + 0.140 * u
    else:
        u = min(1.0, (ax - 1.62) / (TAIL_SPAN_HALF - 1.62))
        f = math.sqrt(max(0.0, 1.0 - u * u))
        mid = -4.350
        le_y = mid + (-4.020 - mid) * f
        te_y = mid + (-4.680 - mid) * f
    return le_y, te_y


def build_typhoon_tailplane(
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[bpy.types.Object, bpy.types.Object]:
    """Build shorter rounded Typhoon TailplaneL/R."""
    xs_pos = [0.06, 0.14, 0.35, 0.65, 0.95, 1.25, 1.50, 1.62, 1.74, 1.84, 1.92, 1.965, 1.980]

    def _build_half(sign: float, name: str) -> bpy.types.Object:
        xs = [sign * x for x in xs_pos]
        if sign < 0:
            xs = list(reversed(xs))
        rings = []
        for x in xs:
            le_y, te_y = typhoon_tail_edges(x)
            chord = max(le_y - te_y, 0.008)
            rings.append([
                (x, le_y - cx * chord, TAIL_Z + cz * chord)
                for cx, cz in airfoil_loop(0.0, 0.40, TAIL_THICKNESS, count=16)
            ])
        return loft(name, rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=180.0)

    return _build_half(-1.0, "TailplaneL"), _build_half(1.0, "TailplaneR")


def build_typhoon_fin_and_rudder(
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[bpy.types.Object, bpy.types.Object, bpy.types.Object]:
    """Build authentic Typhoon vertical Fin (without Tempest dorsal strake) + deep horn-balanced Rudder."""
    z_profile = [
        # (z, le_y, te_y, thick) — calibrated to EK427 / ZO-Z / FM 30-30 at THRUST_Z = -0.050
        (-0.640, -4.50, -4.96, 0.095),
        (-0.580, -4.34, -5.12, 0.100),
        (-0.450, -4.18, -5.24, 0.102),
        (-0.250, -4.00, -5.305, 0.104),
        (0.000, -3.72, -5.326, 0.105),
        (0.150, -3.62, -5.332, 0.105),
        (0.350, -3.77, -5.332, 0.102),
        (0.550, -3.86, -5.332, 0.098),
        (0.850, -3.98, -5.302, 0.092),
        (0.950, -4.02, -5.272, 0.088),
        (1.150, -4.16, -5.182, 0.082),
        (1.250, -4.24, -5.100, 0.078),
        (1.350, -4.34, -5.000, 0.072),
        (1.430, -4.48, -4.900, 0.064),
        (1.480, -4.60, -4.800, 0.056),
        (1.498, -4.68, -4.740, 0.048),
    ]
    rings = []
    for z, le_y, te_y, thick in z_profile:
        chord = max(0.06, le_y - te_y)
        ring = []
        for cx, cz in airfoil_loop(0.0, 0.38, thick, count=18):
            ring.append((cz * chord, le_y - cx * chord, z))
        rings.append(ring)

    fin_obj = loft("Fin", rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=180.0)

    rud_lower = _bisect_split(
        fin_obj, Vector((0.0, -4.68, 0.45)), Vector((0.0, 1.0, 0.0)),
        -0.5, 0.5, "RudderLower", exterior, z_min=-0.8, z_max=1.18,
    )
    rud_horn = _bisect_split(
        fin_obj, Vector((0.0, -4.48, 1.32)), Vector((0.0, 1.0, 0.0)),
        -0.5, 0.5, "RudderHorn", exterior, z_min=1.18, z_max=1.80,
    )

    bpy.ops.object.select_all(action="DESELECT")
    fin_obj.select_set(True)
    bpy.context.view_layer.objects.active = fin_obj
    es_fin = fin_obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    es_fin.use_edge_angle = True
    es_fin.split_angle = math.radians(35.0)
    bpy.ops.object.modifier_apply(modifier=es_fin.name)
    set_part_tag(fin_obj, 7)

    rud_trim = box("RudderTrimTab", (0.0, -5.24, 0.40), (0.018, 0.12, 0.34), exterior, mats["airframe"])
    set_part_tag(rud_lower, 2)
    set_part_tag(rud_horn, 2)
    set_part_tag(rud_trim, 2)
    rud_pivot = Vector((0.0, -4.68, 0.72))
    rud_empty = empty("Rudder", rud_pivot, exterior)
    rud_body = join_meshes("RudderSurface", [rud_lower, rud_horn, rud_trim], exterior)
    repivot_and_parent(rud_body, rud_pivot, rud_empty)
    tail_nav = cylinder("NavLightTail", (0.0, -5.325, TAIL_Z), 0.018, 0.032, exterior, mats["tail_lens"], axis=(0.0, 1.0, 0.0), vertices=10)
    repivot_and_parent(tail_nav, rud_pivot, rud_empty)

    return fin_obj, rud_empty, tail_nav


# ---------------------------------------------------------------------------
# Main Wheel Wells & 4x Protruding 20 mm Hispano Mk II Wing Cannons
# ---------------------------------------------------------------------------


def carve_and_build_wheel_wells(
    wings: list[bpy.types.Object],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> list[bpy.types.Object]:
    """Carve recessed RAF Interior Grey-Green Typhoon wheel bays and add ribs/jacks/brass lines."""
    well_hw: list[bpy.types.Object] = []
    bvh_w = make_bvh(wings)

    def _in_well(x: float, y: float, pad: float = 0.0) -> bool:
        ax = abs(x)
        if math.hypot(ax - 1.15, y - 2.08) < (0.39 + pad):
            return True
        if (1.45 - pad) < ax < (2.02 + pad) and abs(y - 2.10) < (0.11 + pad):
            return True
        return False

    for w_obj in wings:
        bm = bmesh.new()
        bm.from_mesh(w_obj.data)
        bm.faces.ensure_lookup_table()
        for _ in range(2):
            sub_edges = set()
            for f in bm.faces:
                if f.normal.z >= -0.30:
                    continue
                ctr = f.calc_center_median()
                if _in_well(ctr.x, ctr.y, pad=0.14):
                    for e in f.edges:
                        sub_edges.add(e)
            if sub_edges:
                bmesh.ops.subdivide_edges(bm, edges=list(sub_edges), cuts=1, use_grid_fill=True)
                bmesh.ops.triangulate(bm, faces=bm.faces)
            bm.faces.ensure_lookup_table()
        del_faces = [
            f for f in bm.faces
            if f.normal.z < -0.30 and _in_well(f.calc_center_median().x, f.calc_center_median().y, pad=0.012)
        ]
        if del_faces:
            bmesh.ops.delete(bm, geom=del_faces, context="FACES")
        bm.to_mesh(w_obj.data)
        bm.free()
        w_obj.data.update()

    for sign, sfx in ((-1.0, "L"), (1.0, "R")):
        cx, cy, rad = sign * 1.15, 2.08, 0.40
        zlo_c, zhi_c = _surface_z(bvh_w, cx, cy)
        bay_roof_z = min(zhi_c - 0.032, zlo_c + 0.19)

        n_seg = 24
        liner_verts, liner_faces, roof_verts = [], [], []
        for i in range(n_seg):
            ang = math.tau * i / n_seg
            px = cx + rad * math.cos(ang)
            py = cy + rad * math.sin(ang)
            zlo, zhi = _surface_z(bvh_w, px, py)
            z_bot = zlo + 0.002
            z_top = min(zhi - 0.030, max(z_bot + 0.020, zlo + 0.19))
            liner_verts.append((px, py, z_bot))
            liner_verts.append((px, py, z_top))
            roof_verts.append((px, py, z_top))

        for i in range(n_seg):
            ni = (i + 1) % n_seg
            ang_mid = math.tau * (i + 0.5) / n_seg
            px_m = cx + rad * math.cos(ang_mid)
            py_m = cy + rad * math.sin(ang_mid)
            in_gap = (
                (sign > 0 and px_m > cx + 0.20 and 1.98 < py_m < 2.22)
                or (sign < 0 and px_m < cx - 0.20 and 1.98 < py_m < 2.22)
            )
            a0, a1 = 2 * i, 2 * i + 1
            b0, b1 = 2 * ni, 2 * ni + 1
            if not in_gap:
                liner_faces.append((a0, a1, b1, b0))

        roof_idx = len(liner_verts)
        liner_verts.append((cx, cy, bay_roof_z + 0.004))
        liner_verts.extend(roof_verts)
        for i in range(n_seg):
            ni = (i + 1) % n_seg
            liner_faces.append((roof_idx, roof_idx + 1 + ni, roof_idx + 1 + i))

        well_hw.append(mesh_object(f"WheelWellLiner_{sfx}", liner_verts, liner_faces, exterior, mats["wheel_well"], smooth=True))
        rim_pts = []
        for i in range(n_seg):
            ang = math.tau * i / n_seg
            px = cx + rad * math.cos(ang)
            py = cy + rad * math.sin(ang)
            zlo, _ = _surface_z(bvh_w, px, py)
            if not ((sign > 0 and px > cx + 0.20 and 1.98 < py < 2.22) or (sign < 0 and px < cx - 0.20 and 1.98 < py < 2.22)):
                rim_pts.append((px, py, zlo + 0.004))
        if len(rim_pts) >= 4:
            well_hw.append(clean_tube(f"WheelWellRim_{sfx}", rim_pts, 0.011, exterior, mats["wheel_well_rib"], resolution=1))

        tx0, tx1 = sign * 1.45, sign * 2.02
        ty0, ty1 = 1.98, 2.22
        corners = [(tx0, ty0), (tx1, ty0), (tx1, ty1), (tx0, ty1)]
        if sign < 0:
            corners = list(reversed(corners))
        tb_v, tt_v = [], []
        for px, py in corners:
            zlo, zhi = _surface_z(bvh_w, px, py)
            tb_v.append((px, py, zlo + 0.002))
            tt_v.append((px, py, min(zhi - 0.030, max(zlo + 0.020, zlo + 0.16))))
        t_verts = tb_v + tt_v
        t_faces = [(7, 6, 5, 4), (0, 4, 5, 1), (2, 6, 7, 3)]
        t_faces.append((1, 5, 6, 2) if sign > 0 else (3, 7, 4, 0))
        well_hw.append(mesh_object(f"WheelWellTrough_{sfx}", t_verts, t_faces, exterior, mats["wheel_well"], smooth=False))

        for rx_off in (-0.16, 0.0, 0.16):
            rx = cx + sign * rx_off
            half_rib = math.sqrt(max(0.01, (rad - 0.06) ** 2 - rx_off * rx_off))
            _, zhi_r = _surface_z(bvh_w, rx, cy)
            well_hw.append(box(f"WellRib_{sfx}_{rx_off:+.2f}", (rx, cy, zhi_r - 0.065), (0.012, half_rib * 1.15, 0.022), exterior, mats["wheel_well_rib"]))

        j_a = (sign * 1.94, 2.12, _surface_z(bvh_w, sign * 1.94, 2.12)[0] + 0.10)
        j_m = (sign * 1.66, 2.10, _surface_z(bvh_w, sign * 1.66, 2.10)[0] + 0.11)
        j_b = (sign * 1.38, 2.08, _surface_z(bvh_w, sign * 1.38, 2.08)[0] + 0.10)
        well_hw.append(cylinder_between(f"RetractJackBody_{sfx}", j_a, j_m, 0.018, exterior, mats["wheel_well_rib"], vertices=10))
        well_hw.append(cylinder_between(f"RetractJackRod_{sfx}", j_m, j_b, 0.010, exterior, mats["chrome"], vertices=10))
        hyd_pts = [
            (sign * 1.92, 2.02, _surface_z(bvh_w, sign * 1.92, 2.02)[0] + 0.11),
            (sign * 1.56, 2.00, _surface_z(bvh_w, sign * 1.56, 2.00)[0] + 0.11),
            (sign * 1.18, 1.98, _surface_z(bvh_w, sign * 1.18, 1.98)[0] + 0.10),
        ]
        well_hw.append(clean_tube(f"WellHydLine_{sfx}", hyd_pts, 0.005, exterior, mats["hydraulic_brass"], resolution=1))

    return well_hw


# ---------------------------------------------------------------------------
# Propeller (4-blade de Havilland 4.27 m + bulbous Sky spinner)
# ---------------------------------------------------------------------------


def build_propeller_and_spinner(
    shapes: dict[str, list[dict]],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[bpy.types.Object, bpy.types.Object, list[bpy.types.Object]]:
    sp_shape = shapes["Group01/Sphere01"][0]
    sp_v = sp_shape["verts"]
    sp_cx = 0.5 * (min(v.x for v in sp_v) + max(v.x for v in sp_v))
    sp_cz = 0.5 * (min(v.z for v in sp_v) + max(v.z for v in sp_v))
    sp_y_max = max(v.y for v in sp_v)
    sp_y_min = min(v.y for v in sp_v)
    sp_len = max(0.3, sp_y_max - sp_y_min)
    sp_v_fixed = [
        Vector((
            (v.x - sp_cx) * 0.96,
            3.780 + (v.y - sp_y_min) * (4.400 - 3.780) / sp_len,
            (v.z - sp_cz) * 0.96 + THRUST_Z,
        ))
        for v in sp_v
    ]
    spinner_obj = build_mesh_obj(
        "Spinner", sp_v_fixed, sp_shape["faces"], exterior, mats["airframe"],
        subsurf_levels=1, crease_angle_deg=45.0, decimate_ratio=0.55, split_angle_deg=48.0,
    )
    set_part_tag(spinner_obj, 3)

    sp_back_y = min(v.y for v in sp_v_fixed)
    collar = cylinder(
        "SpinnerCollar", (0.0, sp_back_y + 0.014, THRUST_Z), 0.400, 0.036,
        exterior, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=32,
    )

    prop_pivot = Vector((0.0, PROP_Y, THRUST_Z))
    prop_empty = empty("Propeller", prop_pivot, exterior)

    blade_src = shapes["Group01/vint/Cylinder77"][0]
    b_raw_v = blade_src["verts"]
    bx_mid = 0.5 * (min(v.x for v in b_raw_v) + max(v.x for v in b_raw_v))
    by_mid = 0.5 * (min(v.y for v in b_raw_v) + max(v.y for v in b_raw_v))
    b_tip_z = min(v.z for v in b_raw_v)
    r_scale = PROP_RADIUS / max(abs(b_tip_z), 0.5)

    blade_parts = []
    tip_parts = []
    for k in range(4):
        ang = math.radians(45.0 + 90.0 * k)
        rot_m = Matrix.Rotation(ang, 4, "Y")
        verts_k = []
        for v in b_raw_v:
            local = Vector((v.x - bx_mid, v.y - by_mid, v.z * r_scale))
            verts_k.append(prop_pivot + (rot_m @ local))
        b_obj = build_mesh_obj(
            f"PropBladeMesh_{k}", verts_k, blade_src["faces"], exterior, mats["prop_blade"],
            subsurf_levels=0, split_angle_deg=40.0,
        )
        tip_obj = b_obj.copy()
        tip_obj.data = b_obj.data.copy()
        tip_obj.name = f"PropTip_{k}"
        exterior.objects.link(tip_obj)
        tip_obj.data.materials.clear()
        tip_obj.data.materials.append(mats["yellow_tip"])

        for obj_part, keep_tip in ((b_obj, False), (tip_obj, True)):
            bm_b = bmesh.new()
            bm_b.from_mesh(obj_part.data)
            drop = []
            for f in bm_b.faces:
                c = f.calc_center_median()
                r_rad = math.hypot(c.x - prop_pivot.x, c.z - prop_pivot.z)
                is_tip = r_rad >= 2.01
                if is_tip != keep_tip:
                    drop.append(f)
            if drop:
                bmesh.ops.delete(bm_b, geom=drop, context="FACES")
            bm_b.to_mesh(obj_part.data)
            bm_b.free()
            obj_part.data.update()

        blade_parts.append(b_obj)
        tip_parts.append(tip_obj)

    blades = join_meshes("PropellerBlades", blade_parts, exterior)
    repivot_and_parent(blades, prop_pivot, prop_empty)
    tips = join_meshes("PropellerBladeTips", tip_parts, exterior)
    repivot_and_parent(tips, prop_pivot, prop_empty)

    prop_root = cylinder("PropellerRoot", prop_pivot, 0.19, 0.22, exterior, mats["dark"], axis=(0.0, 1.0, 0.0), vertices=24)
    repivot_and_parent(prop_root, prop_pivot, prop_empty)

    return spinner_obj, prop_empty, [collar]


# ---------------------------------------------------------------------------
# Deep Muscular Sabre IIA Chin Radiator Bath, 12x Exhausts & 4x 20 mm Hispanos
# ---------------------------------------------------------------------------


def _build_recoil_spring(
    name: str,
    x: float,
    y_start: float,
    y_end: float,
    z: float,
    coil_radius: float,
    wire_radius: float,
    turns: int,
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
) -> bpy.types.Object:
    """Build a crisp helical recoil spring around an exposed 20 mm Hispano Mk II barrel."""
    pts = []
    steps = turns * 10
    for i in range(steps + 1):
        u = i / steps
        ang = u * turns * math.tau
        pts.append((
            x + coil_radius * math.cos(ang),
            y_start + (y_end - y_start) * u,
            z + coil_radius * math.sin(ang),
        ))
    return clean_tube(name, pts, wire_radius, collection, mat, resolution=0)


def build_chin_radiator_and_sabre_details(
    shapes: dict[str, list[dict]],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
    wing_bvh: BVHTree,
) -> tuple[list[bpy.types.Object], list[bpy.types.Object], bpy.types.Object]:
    af_parts: list[bpy.types.Object] = []
    hw_parts: list[bpy.types.Object] = []

    # 1. Deep, muscular Hawker Typhoon Mk Ib Sabre IIA Chin Radiator Bath ("the beard")
    rad_stations = [
        # (y, half_w, z_top, z_bot) — first two rings fold inward to form recessed intake throat
        (3.48, 0.33, -0.40, -1.08),
        (3.62, 0.35, -0.36, -1.12),
        (3.69, 0.38, -0.31, -1.15),
        (3.56, 0.42, -0.28, -1.195),
        (3.38, 0.44, -0.26, -1.195),
        (3.16, 0.45, -0.25, -1.180),
        (2.90, 0.44, -0.25, -1.095),
        (2.55, 0.43, -0.25, -1.060),
        (2.20, 0.42, -0.26, -1.020),
        (1.75, 0.40, -0.27, -0.970),
        (1.30, 0.37, -0.29, -0.920),
        (0.85, 0.33, -0.32, -0.870),
        (0.42, 0.28, -0.34, -0.820),
    ]
    n_ring = 36
    rad_rings = []
    for y, hw, z_t, z_b in rad_stations:
        zc = 0.5 * (z_t + z_b)
        rz = 0.5 * (z_t - z_b)
        ring = []
        for k in range(n_ring):
            ang = math.tau * k / n_ring
            ca, sa = math.cos(ang), math.sin(ang)
            px = hw * math.copysign(abs(ca) ** 0.85, ca)
            pz = zc + rz * math.copysign(abs(sa) ** (0.85 if sa < 0 else 1.10), sa)
            ring.append((px, y, pz))
        rad_rings.append(ring)
    rad_obj = loft("ChinRadiator", rad_rings, exterior, mats["airframe"], cap_start=False, cap_end=True, split_angle_deg=40.0)
    set_part_tag(rad_obj, 0)
    af_parts.append(rad_obj)

    rad_center_z = -0.72
    hw_parts.append(cylinder("RadIntakeBack", (0.0, 3.49, rad_center_z), 0.35, 0.04, exterior, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=28))
    hw_parts.append(cylinder("OilCoolerRing", (0.0, 3.55, rad_center_z + 0.02), 0.155, 0.040, exterior, mats["metal_strut"], axis=(0.0, 1.0, 0.0), vertices=24))
    hw_parts.append(cylinder("OilCoolerCore", (0.0, 3.555, rad_center_z + 0.02), 0.132, 0.042, exterior, mats["dark"], axis=(0.0, 1.0, 0.0), vertices=20))
    for i in range(-3, 4):
        hw_parts.append(box(f"RadLouvreV_{i}", (i * 0.075, 3.56, rad_center_z), (0.008, 0.04, 0.54), exterior, mats["metal_strut"]))
    for j in range(-3, 4):
        hw_parts.append(box(f"RadLouvreH_{j}", (0.0, 3.56, rad_center_z + j * 0.078), (0.56, 0.04, 0.010), exterior, mats["metal_strut"]))

    hw_parts.append(box("RadExitRecess", (0.0, 0.48, -0.85), (0.36, 0.22, 0.05), exterior, mats["exhaust_bore"]))
    rad_flap_piv = Vector((0.0, 0.56, -0.86))
    rad_flap_empty = empty("RadiatorFlap", rad_flap_piv, exterior)
    rad_flap_mesh = box("RadiatorFlapDoor", (0.0, 0.46, -0.89), (0.38, 0.20, 0.018), exterior, mats["airframe"], rotation=(math.radians(14.0), 0.0, 0.0))
    set_part_tag(rad_flap_mesh, 0)
    repivot_and_parent(rad_flap_mesh, rad_flap_piv, rad_flap_empty)

    # 2. 12x Napier Sabre Recessed Side Exhaust Stubs (`Line18`, `Line32`)
    for key in ("Line18", "Line32"):
        for idx, ex_sh in enumerate(shapes[key]):
            ex_verts = [_map_exhaust_to_typhoon(v) for v in ex_sh["verts"]]
            ex_obj = build_mesh_obj(
                f"ExhaustBank_{key}_{idx}", ex_verts, ex_sh["faces"], exterior, mats["hot_steel"],
                split_angle_deg=44.0,
            )
            hw_parts.append(ex_obj)
            xs = [v.x for v in ex_verts]
            side = 1.0 if sum(xs) > 0 else -1.0
            hw_parts.append(box(f"ExhaustTrough_{key}", (side * 0.495, 2.86, -0.075), (0.035, 1.15, 0.11), exterior, mats["exhaust_bore"]))
            for s_idx in range(6):
                sy = 3.32 - s_idx * 0.190
                hw_parts.append(cylinder(
                    f"ExhaustBore_{key}_{s_idx}",
                    (side * 0.610, sy - 0.04, -0.095),
                    0.021, 0.024, exterior, mats["exhaust_bore"],
                    axis=(side * 0.4, -0.85, -0.25), vertices=10,
                ))

    # 3. 4x Prominent Protruding 20 mm Hispano Mk II Wing Cannons + Tapered Fairing Barrels + Recoil Springs
    cannon_specs = (
        ("In", 2.45, 2.86, -0.530),
        ("Out", 3.05, 2.80, -0.472),
    )
    for side in (-1.0, 1.0):
        sfx = "L" if side < 0 else "R"
        for cname, gx, gy_muzzle, gz in cannon_specs:
            cx = side * gx
            _, _, le_y, _ = typhoon_wing_planform(cx)
            f_rings = []
            for dy, rad in (
                (-0.16, 0.072), (-0.06, 0.062), (0.01, 0.046), (0.05, 0.032),
            ):
                y_pos = le_y + dy
                f_rings.append([
                    (cx + rad * math.cos(a), y_pos, gz + rad * math.sin(a))
                    for a in (math.tau * i / 16 for i in range(16))
                ])
            fairing = loft(f"CannonFairing_{sfx}_{cname}", f_rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=42.0)
            set_part_tag(fairing, 1)
            af_parts.append(fairing)

            y_bar_base = le_y + 0.03
            hw_parts.append(cylinder_between(
                f"CannonBarrel_{sfx}_{cname}",
                (cx, y_bar_base, gz), (cx, gy_muzzle, gz),
                0.019, exterior, mats["gun_metal"], vertices=14,
            ))
            hw_parts.append(_build_recoil_spring(
                f"CannonSpring_{sfx}_{cname}",
                cx, le_y + 0.052, gy_muzzle - 0.032, gz,
                coil_radius=0.025, wire_radius=0.0044, turns=8,
                collection=exterior, mat=mats["metal_strut"],
            ))
            hw_parts.append(cylinder(
                f"CannonMuzzleCollar_{sfx}_{cname}",
                (cx, gy_muzzle - 0.015, gz), 0.024, 0.028,
                exterior, mats["gun_metal"], axis=(0.0, 1.0, 0.0), vertices=14,
            ))
            hw_parts.append(cylinder(
                f"CannonBore_{sfx}_{cname}",
                (cx, gy_muzzle + 0.002, gz), 0.011, 0.014,
                exterior, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=10,
            ))

            blister_rings = []
            for by, bw, bh in (
                (2.38, 0.045, 0.014), (2.22, 0.075, 0.032), (2.02, 0.072, 0.030), (1.82, 0.038, 0.010),
            ):
                _, z_s = _surface_z(wing_bvh, cx, by)
                blister_rings.append([
                    (cx + bw * math.cos(a), by, z_s - 0.006 + bh * max(0.0, math.sin(a)))
                    for a in (math.pi * i / 10 for i in range(11))
                ])
            blister = loft(f"CannonBlister_{sfx}_{cname}", blister_rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=45.0)
            set_part_tag(blister, 1)
            af_parts.append(blister)

    return af_parts, hw_parts, rad_flap_empty


# ---------------------------------------------------------------------------
# Sleek 3D-Model Teardrop Bubble Canopy (`Canopy` + `CanopyHood`) & Pilot
# ---------------------------------------------------------------------------


def build_typhoon_canopy(
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> None:
    """Build clear flat-armoured-windscreen + sleek teardrop bubble canopy aligned strictly to typhoon-1b_cockpit.glb."""
    count = 49
    front_y = _y(WINDSCREEN_S)          # +0.490
    bow_y = _y(WINDSCREEN_S + 0.32)     # +0.170
    rear_y = _y(CANOPY_REAR_S)          # -1.350

    def _section(y: float) -> list[tuple[float, float, float]]:
        width, top = canopy_profile(y)
        base = canopy_base_z(y)
        return canopy_ring(y, width, top, base=base, count=count)

    bow_ring = _section(bow_y)
    front_ring = _section(front_y)

    def _near_x(ring, x_target):
        return min(ring, key=lambda p: abs(p[0] - x_target))

    fl = _near_x(front_ring, -0.185)
    fr = _near_x(front_ring, +0.185)
    bl = _near_x(bow_ring, -0.115)
    br = _near_x(bow_ring, +0.115)

    wind_verts = [fl, fr, br, bl]
    wind_faces = [(0, 1, 2, 3)]

    for s in (-1.0, 1.0):
        top_pt = Vector(br if s > 0 else bl)
        foot_pt = Vector(fr if s > 0 else fl)
        ribs = []
        for k in range(13):
            t = k / 12.0
            y_k = foot_pt.y + (top_pt.y - foot_pt.y) * t
            w_k, c_k = canopy_profile(y_k)
            b_k = canopy_base_z(y_k)
            edge_x = foot_pt.x + (top_pt.x - foot_pt.x) * t
            shoulder = math.acos(min(1.0, (abs(edge_x) / w_k) ** (2.1 / 2.0)))
            start = shoulder if s > 0 else math.pi - shoulder
            end = 0.0 if s > 0 else math.pi
            power = 2.0 / 2.1
            row = []
            for i in range(17):
                ang = start + (end - start) * i / 16.0
                row.append((
                    w_k * math.copysign(abs(math.cos(ang)) ** power, math.cos(ang)),
                    y_k,
                    b_k + (c_k - b_k) * (abs(math.sin(ang)) ** power),
                ))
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

    canopy_obj = mesh_object("Canopy", wind_verts, wind_faces, exterior, mats["glass"], smooth=True, split_angle_deg=42.0)

    wf_parts = []
    wf_corners = [fl, fr, br, bl]
    for i in range(4):
        wf_parts.append(cylinder_between(f"WindArmourFrame_{i}", wf_corners[i], wf_corners[(i + 1) % 4], 0.013, exterior, mats["airframe"], vertices=10))
    for s in (-1.0, 1.0):
        foot_pt = fr if s > 0 else fl
        sill_bow = bow_ring[0] if s > 0 else bow_ring[-1]
        sh_pt = br if s > 0 else bl
        wf_parts.append(cylinder_between(f"WindQuarterSill_{s:+.0f}", foot_pt, sill_bow, 0.013, exterior, mats["airframe"], vertices=10))
        wf_parts.append(cylinder_between(f"WindQuarterArch_{s:+.0f}", sill_bow, sh_pt, 0.012, exterior, mats["airframe"], vertices=10))
    # Rear-view mirror blister on top of windscreen bow
    bow_top = canopy_profile(bow_y)[1]
    wf_parts.append(box("WindscreenMirror", (0.0, bow_y - 0.01, bow_top + 0.015), (0.10, 0.050, 0.036), exterior, mats["airframe"], rotation=(math.radians(-10.0), 0.0, 0.0)))
    # Smoothly sculpted rear fairing behind bubble hood (Y in [-0.83, -0.66])
    rear_ring = _section(rear_y)
    rear_end = [(x * 0.85, rear_y - 0.17, min(z, 0.47)) for x, _, z in rear_ring]
    wf_parts.append(loft("CanopyRearFairing", [rear_ring, rear_end], exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=36.0))
    # Flush windscreen sill collar sealing front windscreen foot to CowlUpperBridge
    foot_collar = [(x * 1.04, y + 0.01, z - 0.012) for x, y, z in front_ring]
    wf_parts.append(clean_tube("WindFootCollar", foot_collar, 0.013, exterior, mats["airframe"], resolution=1))

    wind_frame = join_meshes("WindscreenFrame", wf_parts, exterior)
    set_part_tag(wind_frame, 4)
    repivot_and_parent(wind_frame, Vector((0.0, 0.0, 0.0)), canopy_obj)

    # 2. Sliding Bubble Canopy Hood (`CanopyHood` -> `CanopyHoodGlass` + `CanopyHoodFrame`)
    hood_pivot = Vector((0.0, bow_y, 0.460))
    canopy_hood = empty("CanopyHood", hood_pivot, exterior)
    parent_keep(canopy_hood, canopy_obj)

    ys_hood = [rear_y + (bow_y - rear_y) * i / 14.0 for i in range(15)]
    hood_rings = [_section(y) for y in ys_hood]
    hood_verts = [v for ring in hood_rings for v in ring] + [(0.0, rear_y, canopy_base_z(rear_y))]
    rear_hub_idx = len(hood_verts) - 1
    hood_faces = [
        (i * count + j, i * count + j + 1, (i + 1) * count + j + 1, (i + 1) * count + j)
        for i in range(len(hood_rings) - 1)
        for j in range(count - 1)
    ] + [
        (rear_hub_idx, j + 1, j) for j in range(count - 1)
    ]
    hood_glass = mesh_object("CanopyHoodGlass", hood_verts, hood_faces, exterior, mats["glass"], smooth=True, split_angle_deg=55.0)
    repivot_and_parent(hood_glass, hood_pivot, canopy_hood)

    hf_parts = [
        clean_tube("HoodFrontBow", _section(bow_y), 0.012, exterior, mats["airframe"], resolution=1),
        clean_tube("HoodRearBow", _section(rear_y), 0.011, exterior, mats["airframe"], resolution=1),
    ]
    for s in (-1.0, 1.0):
        idx = 0 if s > 0 else -1
        pts = [r[idx] for r in hood_rings]
        hf_parts.append(clean_tube(f"HoodSlideRail_{s:+.0f}", pts, 0.013, exterior, mats["airframe"], resolution=1))

    hood_frame = join_meshes("CanopyHoodFrame", hf_parts, exterior)
    set_part_tag(hood_frame, 4)
    repivot_and_parent(hood_frame, hood_pivot, canopy_hood)


def build_exterior_cockpit_legacy(mats: dict[str, bpy.types.Material], exterior: bpy.types.Collection) -> bpy.types.Object:
    """Exterior cockpit tub, panel, gyro sight & seated 1944 RAF Typhoon pilot (hidden in hero view)."""
    dy = 0.720  # Shifted forward with authentic EK427 bubble canopy station
    parts = [
        box("ExtCockpitFloor", (0.0, -0.35 + dy, -0.22), (0.58, 1.38, 0.04), exterior, mats["interior"]),
        box("ExtCockpitWallL", (-0.31, -0.35 + dy, 0.12), (0.04, 1.38, 0.64), exterior, mats["interior"]),
        box("ExtCockpitWallR", (0.31, -0.35 + dy, 0.12), (0.04, 1.38, 0.64), exterior, mats["interior"]),
        box("ExtCockpitRear", (0.0, -1.02 + dy, 0.12), (0.54, 0.05, 0.64), exterior, mats["interior"]),
        box("ExtCockpitFront", (0.0, 0.42 + dy, 0.18), (0.54, 0.05, 0.72), exterior, mats["interior"]),
        box("ExtCoamingFront", (0.0, 0.40 + dy, 0.54), (0.48, 0.14, 0.05), exterior, mats["cockpit_dark"], rotation=(math.radians(-10.0), 0.0, 0.0)),
        box("ExtCoamingL", (-0.30, -0.35 + dy, 0.41), (0.045, 1.32, 0.04), exterior, mats["leather"]),
        box("ExtCoamingR", (0.30, -0.35 + dy, 0.41), (0.045, 1.32, 0.04), exterior, mats["leather"]),
        box("ExtPanel", (0.0, 0.32 + dy, 0.38), (0.48, 0.04, 0.36), exterior, mats["cockpit_dark"], rotation=(math.radians(-8.0), 0.0, 0.0)),
        box("ExtSeatPan", (0.0, -0.42 + dy, -0.10), (0.36, 0.32, 0.06), exterior, mats["interior"]),
        box("ExtSeatBack", (0.0, -0.59 + dy, 0.14), (0.34, 0.05, 0.44), exterior, mats["interior"], rotation=(math.radians(8.0), 0.0, 0.0)),
        box("ExtHeadArmour", (0.0, -0.63 + dy, 0.44), (0.30, 0.022, 0.44), exterior, mats["cockpit_dark"]),
        box("ExtHeadPad", (0.0, -0.60 + dy, 0.64), (0.15, 0.065, 0.095), exterior, mats["leather"]),
        box("ExtGyroBase", (0.026, 0.27 + dy, 0.58), (0.11, 0.10, 0.06), exterior, mats["cockpit_dark"]),
        box("ExtGyroGlass", (0.026, 0.23 + dy, 0.65), (0.13, 0.008, 0.075), exterior, mats["glass"], rotation=(math.radians(24.0), 0.0, 0.0)),
        cylinder_between("ExtStick", (0.0, -0.02 + dy, -0.18), (0.0, 0.01 + dy, 0.24), 0.018, exterior, mats["cockpit_dark"], vertices=10),
    ]

    # Seated 1944 RAF Typhoon Mk Ib Pilot Figure (proportioned cleanly inside sleek 0.85 m canopy)
    parts.append(clean_tube("PilotTorso", [(0.0, -0.46 + dy, -0.02), (0.0, -0.47 + dy, 0.22), (0.0, -0.47 + dy, 0.44)], 0.150, exterior, mats["pilot_suit"], resolution=1))
    parts.append(box("PilotShoulders", (0.0, -0.47 + dy, 0.42), (0.36, 0.16, 0.12), exterior, mats["pilot_suit"]))
    parts.append(box("PilotMaeWestCollar", (0.0, -0.45 + dy, 0.48), (0.22, 0.17, 0.065), exterior, mats["pilot_mae_west"]))
    for s in (-1.0, 1.0):
        parts.append(box(f"PilotMaeWestLobe_{s:+.0f}", (s * 0.082, -0.37 + dy, 0.28), (0.105, 0.085, 0.24), exterior, mats["pilot_mae_west"], rotation=(math.radians(-6.0), 0.0, 0.0)))
        parts.append(box(f"PilotHarness_{s:+.0f}", (s * 0.088, -0.34 + dy, 0.28), (0.035, 0.025, 0.34), exterior, mats["harness"], rotation=(math.radians(-6.0), 0.0, 0.0)))
        parts.append(cylinder_between(f"PilotThigh_{s:+.0f}", (s * 0.10, -0.40 + dy, -0.02), (s * 0.11, -0.08 + dy, -0.04), 0.065, exterior, mats["pilot_suit"], vertices=10))
        parts.append(cylinder_between(f"PilotShin_{s:+.0f}", (s * 0.11, -0.08 + dy, -0.04), (s * 0.11, 0.18 + dy, -0.14), 0.052, exterior, mats["pilot_suit"], vertices=10))
    parts.append(cylinder_between("PilotArmR_Upper", (0.17, -0.44 + dy, 0.41), (0.15, -0.22 + dy, 0.24), 0.046, exterior, mats["pilot_suit"], vertices=10))
    parts.append(cylinder_between("PilotArmR_Fore", (0.15, -0.22 + dy, 0.24), (0.03, 0.01 + dy, 0.25), 0.040, exterior, mats["pilot_suit"], vertices=10))
    parts.append(cylinder("PilotGloveR", (0.02, 0.01 + dy, 0.25), 0.038, 0.07, exterior, mats["leather"], axis=(0.0, 1.0, 0.0), vertices=10))
    parts.append(cylinder_between("PilotArmL_Upper", (-0.17, -0.44 + dy, 0.41), (-0.23, -0.24 + dy, 0.25), 0.046, exterior, mats["pilot_suit"], vertices=10))
    parts.append(cylinder_between("PilotArmL_Fore", (-0.23, -0.24 + dy, 0.25), (-0.27, 0.06 + dy, 0.29), 0.040, exterior, mats["pilot_suit"], vertices=10))
    parts.append(cylinder("PilotGloveL", (-0.27, 0.06 + dy, 0.29), 0.036, 0.07, exterior, mats["leather"], axis=(0.0, 1.0, 0.0), vertices=10))
    # Scarf, neck, helmeted head (crown Z=+0.745, cleanly below 0.85 m canopy)
    parts.append(cylinder("PilotScarf", (0.0, -0.46 + dy, 0.50), 0.080, 0.055, exterior, mats["pilot_scarf"], axis=(0.0, 0.0, 1.0), vertices=14))
    parts.append(cylinder("PilotNeck", (0.0, -0.45 + dy, 0.54), 0.054, 0.065, exterior, mats["pilot_skin"], axis=(0.0, 0.0, 1.0), vertices=12))
    head_rings = []
    for hz, rx, ry in (
        (0.545, 0.072, 0.084), (0.590, 0.094, 0.108), (0.645, 0.098, 0.114),
        (0.695, 0.088, 0.104), (0.730, 0.058, 0.070), (0.745, 0.022, 0.026),
    ):
        head_rings.append([(rx * math.cos(a), -0.42 + dy + ry * math.sin(a), hz) for a in (math.tau * i / 16 for i in range(16))])
    parts.append(loft("PilotHelmet", head_rings, exterior, mats["leather"], cap_start=True, cap_end=True, split_angle_deg=45.0))
    for s in (-1.0, 1.0):
        parts.append(cylinder(f"PilotGoggleLens_{s:+.0f}", (s * 0.030, -0.318 + dy, 0.658), 0.021, 0.022, exterior, mats["cockpit_dark"], axis=(0.0, 1.0, 0.0), vertices=12))
    parts.append(loft("PilotOxygenMask", [
        [(0.042 * math.cos(a), -0.318 + dy, 0.590 + 0.040 * math.sin(a)) for a in (math.tau * i / 12 for i in range(12))],
        [(0.026 * math.cos(a), -0.274 + dy, 0.578 + 0.024 * math.sin(a)) for a in (math.tau * i / 12 for i in range(12))],
    ], exterior, mats["cockpit_dark"], cap_start=True, cap_end=True, split_angle_deg=45.0))
    parts.append(clean_tube("PilotOxyHose", [(0.0, -0.280 + dy, 0.572), (0.04, -0.280 + dy, 0.47), (0.06, -0.33 + dy, 0.36)], 0.011, exterior, mats["cockpit_dark"], resolution=1))

    return join_meshes("CanopyFrameLegacy", parts, exterior)


def build_fallback_cockpit(cockpit: bpy.types.Collection, mats: dict[str, bpy.types.Material]) -> None:
    """Minimal fallback CockpitInterior + Needle* contract nodes for headless/no-hero runs."""
    dy = 0.720
    root = empty("CockpitInterior", (0.0, 0.0, 0.0), cockpit)
    parts = [
        box("FallbackFloor", (0.0, -0.35 + dy, -0.22), (0.58, 1.35, 0.04), cockpit, mats["interior"]),
        box("FallbackPanel", (0.0, 0.32 + dy, 0.38), (0.48, 0.04, 0.36), cockpit, mats["cockpit_dark"], rotation=(math.radians(-8.0), 0.0, 0.0)),
        box("FallbackSeat", (0.0, -0.45 + dy, 0.06), (0.36, 0.32, 0.38), cockpit, mats["interior"]),
    ]
    static_mesh = join_meshes("CockpitStatic", parts, cockpit)
    parent_keep(static_mesh, root)

    needle_names = (
        "NeedleAirspeed", "NeedleAltimeter", "NeedleRpm",
        "NeedleManifold", "NeedleCoolant", "NeedleFuel", "NeedleOil",
    )
    for idx, name in enumerate(needle_names):
        x = (-1.5 + (idx % 4)) * 0.10
        z = 0.44 - (idx // 4) * 0.115
        n_obj = gauge_needle(name, (x, 0.29 + dy, z), 0.036, cockpit, mats["needle"])
        parent_keep(n_obj, root)


# ---------------------------------------------------------------------------
# Articulated Wide-Track Dowty Levered Landing Gear (`GearMainL/R`, `GearDoorsL/R`, `GearTail`)
# ---------------------------------------------------------------------------


def build_landing_gear(
    shapes: dict[str, list[dict]],
    f_rear: bpy.types.Object,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> None:
    """Build Typhoon Mk Ib wide-track (4.14 m) Dowty levered main gear + contoured doors + retractable tailwheel."""
    bvh_rear = make_bvh([f_rear])
    tyre_srcs = [shapes["Torus06"][0], shapes["Torus07"][0]]
    tyre_srcs.sort(key=lambda d: sum(v.x for v in d["verts"]) / len(d["verts"]))

    def build_cambered_door(
        name: str,
        side_s: float,
        stations: list[tuple[float, float, float, float, float]],
        camber: float = 0.018,
        thickness: float = 0.014,
    ) -> bpy.types.Object:
        """Loft a beveled, smoothly cambered aerodynamic gear fairing door."""
        rings = []
        n_c = 6
        for cx, yf, ya, cz, b_scale in stations:
            pts_out = []
            pts_in = []
            for k in range(n_c):
                u = k / (n_c - 1)
                yk = yf + (ya - yf) * u
                arch = math.sin(math.pi * u) * camber * b_scale
                t_edge = thickness * (0.45 + 0.55 * math.sin(math.pi * u))
                pts_out.append((cx + side_s * (arch + 0.5 * t_edge), yk, cz))
                pts_in.append((cx + side_s * (arch - 0.5 * t_edge), yk, cz))
            ring = pts_out + list(reversed(pts_in))
            rings.append(ring if side_s > 0 else list(reversed(ring)))
        return loft(name, rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=36.0)

    for idx, (side, suffix) in enumerate(((-1.0, "L"), (1.0, "R"))):
        pivot = Vector((side * 1.98, 2.08, -0.62))
        gear_empty = empty(f"GearMain{suffix}", pivot, exterior)

        wheel_center = Vector((side * MAIN_WHEEL_POS[0], MAIN_WHEEL_POS[1], MAIN_WHEEL_POS[2]))
        knuckle = Vector((side * 2.02, 2.16, -1.62))
        oleo_top = Vector((side * 2.00, 2.12, -1.24))
        axle_in = Vector((side * 1.96, MAIN_WHEEL_POS[1], MAIN_WHEEL_POS[2]))

        upper_parts = [
            cylinder_between(f"GearUpperLeg_{suffix}", pivot, oleo_top, 0.056, exterior, mats["metal_strut"], vertices=16),
            cylinder_between(f"GearRetractBrace_{suffix}", Vector((side * 1.38, 2.04, -0.66)), pivot + (oleo_top - pivot) * 0.52, 0.024, exterior, mats["metal_strut"], vertices=10),
            cylinder_between(f"GearOleoCollar_{suffix}", pivot + (oleo_top - pivot) * 0.90, oleo_top, 0.062, exterior, mats["dark"], vertices=16),
            cylinder_between(f"ScissorUpper_{suffix}", oleo_top + Vector((0.0, -0.055, 0.0)), knuckle + Vector((0.0, -0.08, 0.0)), 0.012, exterior, mats["metal_strut"], vertices=8),
            clean_tube(
                f"BrakeHose_{suffix}",
                [pivot + Vector((0.0, -0.04, 0.0)), oleo_top + Vector((0.0, -0.05, 0.0)), knuckle + Vector((0.0, -0.06, 0.0)), wheel_center - Vector((side * 0.11, 0.0, 0.0))],
                0.007, exterior, mats["dark"], resolution=1,
            ),
        ]
        assembly = join_meshes(f"GearAssembly{suffix}", upper_parts, exterior)
        repivot_and_parent(assembly, pivot, gear_empty)

        leg_vec = knuckle - pivot
        od_stations = []
        for frac, y_fwd_off, y_aft_off, bulge in (
            (0.06, 0.155, -0.165, 0.65),
            (0.30, 0.145, -0.150, 1.00),
            (0.60, 0.128, -0.128, 1.05),
            (0.84, 0.112, -0.105, 0.90),
            (0.96, 0.090, -0.085, 0.55),
        ):
            pt = pivot + leg_vec * frac + Vector((side * 0.055, 0.0, 0.0))
            od_stations.append((pt.x, pt.y + y_fwd_off, pt.y + y_aft_off, pt.z, bulge))
        outer_door = build_cambered_door(f"GearOuterDoor_{suffix}", side, od_stations, camber=0.020, thickness=0.014)

        id_stations = [
            (side * 0.720, 2.32, 1.84, -0.74, 0.50),
            (side * 0.735, 2.30, 1.87, -0.84, 1.00),
            (side * 0.745, 2.27, 1.90, -0.92, 0.95),
            (side * 0.750, 2.24, 1.92, -0.99, 0.55),
        ]
        inner_door = build_cambered_door(f"GearInnerDoor_{suffix}", side, id_stations, camber=0.016, thickness=0.014)
        doors_joined = join_meshes(f"GearDoors{suffix}", [outer_door, inner_door], exterior)
        set_part_tag(doors_joined, 6)
        repivot_and_parent(doors_joined, pivot, gear_empty)

        oleo_empty = empty(f"GearOleo{suffix}", wheel_center, exterior)
        parent_keep(oleo_empty, gear_empty)
        lower_parts = [
            cylinder_between(f"OleoChrome_{suffix}", oleo_top, knuckle, 0.036, exterior, mats["chrome"], vertices=16),
            cylinder_between(f"LeverLink_{suffix}", knuckle, axle_in, 0.032, exterior, mats["metal_strut"], vertices=14),
            cylinder_between(f"GearAxle_{suffix}", axle_in, wheel_center, 0.034, exterior, mats["metal_strut"], vertices=12),
            cylinder_between(f"ScissorLower_{suffix}", knuckle + Vector((0.0, -0.08, 0.0)), axle_in + Vector((0.0, -0.04, 0.04)), 0.012, exterior, mats["metal_strut"], vertices=8),
        ]
        oleo_mesh = join_meshes(f"GearOleoPiston{suffix}", lower_parts, exterior)
        repivot_and_parent(oleo_mesh, wheel_center, oleo_empty)

        wheel_empty = empty(f"GearWheel{suffix}", wheel_center, exterior)
        parent_keep(wheel_empty, oleo_empty)

        tsrc = tyre_srcs[idx]
        tv = tsrc["verts"]
        tc = Vector((0.5 * (min(v.x for v in tv) + max(v.x for v in tv)),
                     0.5 * (min(v.y for v in tv) + max(v.y for v in tv)),
                     0.5 * (min(v.z for v in tv) + max(v.z for v in tv))))
        r_raw = max(0.05, 0.5 * (max(v.z for v in tv) - min(v.z for v in tv)))
        w_raw = max(0.05, max(v.x for v in tv) - min(v.x for v in tv))
        sx_w = MAIN_WHEEL_WIDTH / w_raw
        sr_w = MAIN_WHEEL_RADIUS / r_raw
        tyre_verts = [
            Vector(((v.x - tc.x) * sx_w + wheel_center.x,
                    (v.y - tc.y) * sr_w + wheel_center.y,
                    (v.z - tc.z) * sr_w + wheel_center.z))
            for v in tv
        ]
        tyre_obj = build_mesh_obj(f"GearTyre_{suffix}", tyre_verts, tsrc["faces"], exterior, mats["tyre"], split_angle_deg=50.0)
        hub_obj = cylinder(f"GearHub_{suffix}", wheel_center, 0.175, MAIN_WHEEL_WIDTH * 0.92, exterior, mats["metal_hub"], axis=(1.0, 0.0, 0.0), vertices=24)
        wheel_parts = [tyre_obj, hub_obj]
        for sp_k in range(4):
            ang_s = sp_k * math.pi * 0.5 + math.radians(45.0)
            p_a = wheel_center + Vector((side * 0.090, 0.04 * math.cos(ang_s), 0.04 * math.sin(ang_s)))
            p_b = wheel_center + Vector((side * 0.090, 0.155 * math.cos(ang_s), 0.155 * math.sin(ang_s)))
            wheel_parts.append(cylinder_between(f"HubSpoke_{suffix}_{sp_k}", p_a, p_b, 0.015, exterior, mats["dark"], vertices=8))

        wheel_mesh = join_meshes(f"GearTyreHub{suffix}", wheel_parts, exterior)
        repivot_and_parent(wheel_mesh, wheel_center, wheel_empty)

    # Tail Landing Gear (`GearTail` -> `GearAssemblyTail` + `GearWheelTail`) at Z_bottom = -1.20 m
    def rear_belly_z(xq: float, yq: float) -> float:
        hit, _, _, _ = bvh_rear.ray_cast(Vector((xq, yq, -2.0)), Vector((0.0, 0.0, 1.0)), 3.0)
        return hit.z if hit is not None else -0.44

    tail_pivot = Vector((0.0, -4.42, rear_belly_z(0.0, -4.42) + 0.05))
    tail_empty = empty("GearTail", tail_pivot, exterior)
    tail_wheel_center = Vector(TAIL_WHEEL_POS)
    tail_fork_top = Vector((0.0, -4.47, -0.84))

    tail_parts = [
        cylinder_between("GearTailLeg", tail_pivot, tail_fork_top, 0.034, exterior, mats["metal_strut"], vertices=12),
        cylinder_between("GearTailCollar", tail_pivot + Vector((0.0, -0.02, -0.22)), tail_fork_top, 0.042, exterior, mats["dark"], vertices=12),
        cylinder_between("GearTailForkL", (-0.060, -4.47, -0.86), (-0.060, -4.50, -1.04), 0.013, exterior, mats["metal_strut"], vertices=8),
        cylinder_between("GearTailForkR", (0.060, -4.47, -0.86), (0.060, -4.50, -1.04), 0.013, exterior, mats["metal_strut"], vertices=8),
        cylinder_between("GearTailAxle", (-0.064, -4.50, -1.04), (0.064, -4.50, -1.04), 0.015, exterior, mats["metal_strut"], vertices=8),
    ]
    # BVH-flush twin clamshell tailwheel bay doors hugging the curved aft fuselage belly (zero gap!)
    for side in (-1.0, 1.0):
        td_rings = []
        for yk in (-4.56, -4.47, -4.37, -4.27):
            zb = rear_belly_z(side * 0.045, yk)
            z_hinge = zb + 0.025
            z_lip = zb - 0.115
            x_h = side * 0.042
            x_l = side * 0.088
            ring = [
                (x_h - side * 0.006, yk, z_hinge),
                (x_h + side * 0.006, yk, z_hinge),
                (x_l + side * 0.006, yk, z_lip),
                (x_l - side * 0.006, yk, z_lip),
            ]
            td_rings.append(ring if side > 0 else list(reversed(ring)))
        td_obj = loft(f"GearTailDoor_{side:+.0f}", td_rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=35.0)
        set_part_tag(td_obj, 6)
        tail_parts.append(td_obj)

    tail_assembly = join_meshes("GearAssemblyTail", tail_parts, exterior)
    repivot_and_parent(tail_assembly, tail_pivot, tail_empty)

    tail_wheel_empty = empty("GearWheelTail", tail_wheel_center, exterior)
    parent_keep(tail_wheel_empty, tail_empty)

    tw_verts: list[Vector] = []
    tw_faces: list[tuple[int, ...]] = []
    r_in, r_out = 0.072, TAIL_WHEEL_RADIUS
    r_mid = 0.5 * (r_in + r_out)
    r_tube = 0.5 * (r_out - r_in)
    prof = [
        (0.044, r_in), (0.048, r_mid - 0.5 * r_tube), (0.038, r_mid + 0.45 * r_tube),
        (0.021, r_out - 0.004), (0.000, r_out), (-0.021, r_out - 0.004),
        (-0.038, r_mid + 0.45 * r_tube), (-0.048, r_mid - 0.5 * r_tube), (-0.044, r_in),
    ]
    n_seg, n_p = 24, len(prof)
    for si in range(n_seg):
        ang = math.tau * si / n_seg
        cy, cz = math.cos(ang), math.sin(ang)
        for px, pr in prof:
            tw_verts.append(Vector((tail_wheel_center.x + px, tail_wheel_center.y + pr * cy, tail_wheel_center.z + pr * cz)))
    for si in range(n_seg):
        sn = (si + 1) % n_seg
        for pi in range(n_p - 1):
            tw_faces.append((si * n_p + pi, sn * n_p + pi, sn * n_p + pi + 1, si * n_p + pi + 1))

    tw_parts = [
        mesh_object("TailTyre", tw_verts, tw_faces, exterior, mats["tyre"], smooth=True, split_angle_deg=55.0),
        cylinder("TailHub", tail_wheel_center, 0.074, 0.090, exterior, mats["metal_hub"], axis=(1.0, 0.0, 0.0), vertices=24),
    ]
    tail_wheel_mesh = join_meshes("GearTyreHubTail", tw_parts, exterior)
    repivot_and_parent(tail_wheel_mesh, tail_wheel_center, tail_wheel_empty)


# ---------------------------------------------------------------------------
# 4K Geometry Buffer Baking (Position, Normal, PartTag)
# ---------------------------------------------------------------------------


def bake_geometry_buffers(objects: list[bpy.types.Object], out_dir: str, size: int = 4096) -> None:
    """Bake 4K UV-space world Position, Normal, and PartTag buffers via Cycles EMIT."""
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
        print(f"[typhoon-1b] baked {out_npy} ({arr.shape})")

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
    zip_path = root / "art" / "reference-models" / "tempest-manilov" / "source" / "tempest.zip"
    model_dir = root / "game" / "assets" / "aircraft" / ID / "model"
    source_dir = root / "art" / "aircraft" / ID
    texture_dir = model_dir / "textures"
    texture_dir.mkdir(parents=True, exist_ok=True)
    source_dir.mkdir(parents=True, exist_ok=True)

    # 1. Extract verified CC BY 4.0 manilov.ap 3D shapes (including kab_G_G01 canopy)
    shapes = _parse_vrml_shapes(str(zip_path))
    _sync_canopy_profile_from_vrml(shapes)

    # 2. Rebuild cleanly into Iron Skies collections & contract nodes
    reset_scene()
    exterior = new_collection("EXTERIOR")
    cockpit = new_collection("COCKPIT")
    mats = create_materials(str(texture_dir))

    # --- Fuselage (`FuselageFront`, `FuselageCenter`, `FuselageRear`) ---
    _f_front, _f_center, f_rear = build_and_slice_fuselage(shapes["fuz_L_L02"][0], mats, exterior)

    # --- Thick NACA 2219 Typhoon Wings, Fillets, Flaps, Ailerons & Wheel Wells ---
    wing_l, wing_r, wing_fillets = build_typhoon_wings_and_fillets(mats, exterior)

    # Flap hinge planes: the trailing edge sweeps forward outboard, so the left hinge
    # normal is (+k, 1, 0) and the right (-k, 1, 0) (the sign was mirrored: wedge flaps).
    flap_l = _bisect_split(
        wing_l, Vector((-2.10, 0.90, -0.56)), Vector((0.14, 1.0, 0.0)).normalized(),
        -3.72, -0.58, "FlapSurfL", exterior,
    )
    flap_r = _bisect_split(
        wing_r, Vector((2.10, 0.90, -0.56)), Vector((-0.14, 1.0, 0.0)).normalized(),
        0.58, 3.72, "FlapSurfR", exterior,
    )
    # Ailerons |x| 3.74..6.06 on a straight hinge, leading edge at 72 % of the local chord
    # at both ends. The old hinge plane had its sweep mirrored (left (-0.14, 1, 0)): a
    # 0.79 m wedge at the root tapering to 0.17 m at the tip.
    ail_fit = {}
    for sfx, wing, side in (("L", wing_l, -1.0), ("R", wing_r, 1.0)):
        y_root, y_tip = chord_fraction_hinge([wing], side, 3.74, 6.06, 0.72, y_probe=1.30)
        res = rebuild_trailing_surface(
            f"AileronSurf{sfx}", side, 3.74, 6.06, y_root, y_tip, [wing], [wing],
            exterior, mats["airframe"], cove_name=f"WingCove{sfx}", n_span=18, n_chord=10,
        )
        join_meshes(wing.name, [wing, res.cove], exterior)
        ail_fit[sfx] = res
    ail_l, ail_r = ail_fit["L"].obj, ail_fit["R"].obj

    for w in (wing_l, wing_r):
        bpy.ops.object.select_all(action="DESELECT")
        w.select_set(True)
        bpy.context.view_layer.objects.active = w
        es = w.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        es.use_edge_angle = True
        es.split_angle = math.radians(36.0)
        bpy.ops.object.modifier_apply(modifier=es.name)
        set_part_tag(w, 1)

    wing_bvh = make_bvh([wing_l, wing_r])
    well_hw = carve_and_build_wheel_wells([wing_l, wing_r], mats, exterior)

    for sfx, fl_obj in (("L", flap_l), ("R", flap_r)):
        set_part_tag(fl_obj, 5)
        piv = fit_leading_edge_pivot(fl_obj)
        fl_empty = empty(f"Flap{sfx}", piv, exterior)
        repivot_and_parent(fl_obj, piv, fl_empty)

    for sfx, ail_obj, side in (("L", ail_l, -1.0), ("R", ail_r, 1.0)):
        set_part_tag(ail_obj, 2)
        # Trim tab laid along the aileron trailing edge (|x| 3.90..4.30); the old fixed
        # side * -8 deg yaw was mirrored and stood the tab out across the edge.
        tab_ctr, tab_yaw = trim_tab_pose(ail_obj, side, 3.90, 4.30)
        trim = box(f"AileronTrim_{sfx}", tuple(tab_ctr), (0.40, 0.06, 0.007), exterior, mats["airframe"], rotation=(0.0, side * math.radians(-5.2), tab_yaw))
        set_part_tag(trim, 2)
        ail_joined = join_meshes(f"AileronMesh_{sfx}", [ail_obj, trim], exterior)
        piv = ail_fit[sfx].pivot.copy()  # on the straight hinge axis (runtime pivot 0)
        ail_empty = empty(f"Aileron{sfx}", piv, exterior)
        repivot_and_parent(ail_joined, piv, ail_empty)

    # --- Shorter Rounded Typhoon Tailplanes & Elevators ---
    tp_l, tp_r = build_typhoon_tailplane(mats, exterior)
    elev_l = _bisect_split(
        tp_l, Vector((-1.0, -4.46, TAIL_Z)), Vector((-0.07, 1.0, 0.0)).normalized(),
        -1.92, -0.12, "ElevatorSurfL", exterior,
    )
    elev_r = _bisect_split(
        tp_r, Vector((1.0, -4.46, TAIL_Z)), Vector((0.07, 1.0, 0.0)).normalized(),
        0.12, 1.92, "ElevatorSurfR", exterior,
    )
    for tp in (tp_l, tp_r):
        bpy.ops.object.select_all(action="DESELECT")
        tp.select_set(True)
        bpy.context.view_layer.objects.active = tp
        es = tp.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        es.use_edge_angle = True
        es.split_angle = math.radians(34.0)
        bpy.ops.object.modifier_apply(modifier=es.name)
        set_part_tag(tp, 8)
    for sfx, el_obj, side in (("L", elev_l, -1.0), ("R", elev_r, 1.0)):
        set_part_tag(el_obj, 2)
        te_pts = [v.co for v in el_obj.data.vertices if 0.45 <= abs(v.co.x) <= 0.85]
        te_y = min((p.y for p in te_pts), default=-4.74) + 0.025
        te_z = sum(p.z for p in te_pts if p.y <= te_y + 0.01) / max(1, sum(1 for p in te_pts if p.y <= te_y + 0.01)) if te_pts else TAIL_Z
        etrim = box(f"ElevatorTrim_{sfx}", (side * 0.65, te_y, te_z), (0.34, 0.055, 0.007), exterior, mats["airframe"])
        set_part_tag(etrim, 2)
        el_joined = join_meshes(f"ElevatorMesh_{sfx}", [el_obj, etrim], exterior)
        piv = fit_leading_edge_pivot(el_joined)
        el_empty = empty(f"Elevator{sfx}", piv, exterior)
        repivot_and_parent(el_joined, piv, el_empty)

    # --- Typhoon Vertical Fin & Horn-Balanced Rudder (without Tempest dorsal strake) ---
    fin_obj, _, _ = build_typhoon_fin_and_rudder(mats, exterior)

    # --- Deep Chin Radiator, 12x Exhausts, 4x Protruding 20 mm Hispano Mk II Cannons ---
    cowl_af, cowl_hw, _ = build_chin_radiator_and_sabre_details(shapes, mats, exterior, wing_bvh)

    # --- Bulbous Spinner & 4-Blade de Havilland Propeller ---
    spinner_obj, _, sp_hw = build_propeller_and_spinner(shapes, mats, exterior)

    # --- Fine Exterior Hardware (Pitot, Dorsal/Ventral Aerials, Nav Lights, Fuel Caps, Store Pads) ---
    extra_hw: list[bpy.types.Object] = []
    px = -4.60
    le_p = typhoon_wing_planform(px)[2]
    pz_lo, _ = _surface_z(wing_bvh, px, le_p - 0.12)
    extra_hw.append(cylinder_between("PitotMast", (px, le_p - 0.12, pz_lo + 0.02), (px, le_p - 0.12, pz_lo - 0.13), 0.013, exterior, mats["chrome"], vertices=8))
    extra_hw.append(cylinder_between("PitotTube", (px, le_p - 0.12, pz_lo - 0.13), (px, le_p + 0.34, pz_lo - 0.13), 0.011, exterior, mats["chrome"], vertices=8))

    extra_hw.append(cylinder_between("AntennaMast", (0.0, -2.05, 0.36), (0.0, -2.08, 0.90), 0.014, exterior, mats["dark"], vertices=8))
    extra_hw.append(cylinder_between("AerialWire", (0.0, -2.08, 0.89), (0.0, -4.60, 1.44), 0.003, exterior, mats["dark"], vertices=6))
    extra_hw.append(cylinder_between("IFFBayonet", (0.0, -0.45, -0.84), (0.0, -0.45, -1.10), 0.011, exterior, mats["dark"], vertices=8))

    _, _, le_tip, z_tip = typhoon_wing_planform(6.28)
    extra_hw.append(cylinder("NavLightL", (-6.28, le_tip - 0.08, z_tip), 0.022, 0.045, exterior, mats["port_lens"], axis=(0.0, 1.0, 0.0), vertices=10))
    extra_hw.append(cylinder("NavLightR", (6.28, le_tip - 0.08, z_tip), 0.022, 0.045, exterior, mats["starboard_lens"], axis=(0.0, 1.0, 0.0), vertices=10))

    extra_hw.append(cylinder("FuelCapFwd", (0.0, 1.55, 0.550), 0.055, 0.012, exterior, mats["metal_hub"], axis=(0.0, 0.0, 1.0), vertices=16))
    extra_hw.append(cylinder("FuelCapAft", (0.0, -1.65, 0.440), 0.048, 0.012, exterior, mats["metal_hub"], axis=(0.0, 0.0, 1.0), vertices=16))

    for sx in (-1.0, 1.0):
        for hx in (1.80, 2.20, 2.40, 3.00, 3.60):
            zlo_h, _ = _surface_z(wing_bvh, sx * hx, 1.15)
            extra_hw.append(box(f"StorePad_{sx:+.0f}_{hx:.1f}", (sx * hx, 1.15, zlo_h - 0.004), (0.055, 0.34, 0.010), exterior, mats["metal_strut"]))

    # --- Consolidate Static Airframe & Hardware ---
    static_af = [wing_l, wing_r, tp_l, tp_r, fin_obj, spinner_obj] + wing_fillets + cowl_af
    join_meshes("ExteriorStatic", static_af, exterior)
    join_meshes("ExteriorHardware", well_hw + cowl_hw + sp_hw + extra_hw, exterior)

    # --- Sleek Teardrop Canopy (`Canopy` + `CanopyHood`), Exterior Tub + Pilot (`CanopyFrameLegacy`) ---
    build_typhoon_canopy(mats, exterior)
    build_exterior_cockpit_legacy(mats, exterior)
    build_fallback_cockpit(cockpit, mats)

    # --- Articulated Wide-Track Dowty Landing Gear ---
    build_landing_gear(shapes, f_rear, mats, exterior)

    # --- Contract Empties ---
    empty("DamageSmokeAnchor", (0.0, 2.80, THRUST_Z + 0.05), exterior)

    # 3. Single 4K non-overlapping UV atlas for all `airframe` meshes + UVs for hardware
    painted = textured_objects(collection_objects(exterior), "airframe")
    atlas_unwrap(painted, margin=0.0045)
    others = [
        obj for obj in collection_objects(exterior) + collection_objects(cockpit)
        if obj.type == "MESH" and obj not in painted
    ]
    uv_unwrap_all(others)

    # 4. Bake 2K Cycles AO + 4K world geometry buffers, then synthesize 4K PBR maps
    ao_path = str(texture_dir / "typhoon_camo_ao.png")
    if not fast:
        cache_dir = os.path.expanduser("~/.cache/iron-skies/agy-typhoon/skin_bake")
        os.makedirs(cache_dir, exist_ok=True)
        bake_atlas_ao(painted, ao_path, size=2048)
        shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))
        bake_geometry_buffers(painted, cache_dir, size=4096)

        subprocess.run(
            [
                "python3",
                str(Path(__file__).resolve().parent / "build_typhoon_skin.py"),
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

    # 5. Scene metadata, save .blend, and export LOD0 GLB
    scene = bpy.context.scene
    scene["aircraft_id"] = ID
    scene["display_name"] = "Hawker Typhoon Mk Ib"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG"
    scene["model_variant"] = "Typhoon Mk Ib (No. 198 Sqn TP-V MN526, CC BY 4.0 manilov.ap 3D base)"

    bpy.context.preferences.filepaths.save_version = 0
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
