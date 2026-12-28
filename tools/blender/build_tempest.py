"""Build the photoreal Hawker Tempest Mk V exterior solely from the CC BY 4.0 manilov.ap base mesh.

Reproducible pipeline (3D-model driven — no blueprint/card tracing):
  1. Imports the CC BY 4.0 Hawker Tempest base mesh by `manilov.ap`
     (`art/reference-models/tempest-manilov/source/tempest.zip` -> `tempest.WRL`),
     strips all third-party VRML materials/textures and pilot placeholder, and
     transforms from VRML (+Z nose, +Y up, +X port) into the Iron Skies Blender
     frame (+Y nose, +X starboard, +Z up, origin at eye/CoG), scaled to exact
     12.50 m wingspan and 10.26 m length.
  2. Derives the sleek teardrop canopy profile (`CANOPY_TOP_POINTS`,
     `CANOPY_WIDTH_POINTS`, `FUSELAGE_TOP`, `SILL_Z`, and compatibility exports
     imported by untouched `build_tempest_cockpit.py`) directly from `tempest.WRL`
     (`kab_G_G01` & `fuz_L_L02`, ~0.47 m bubble above raw sill), sculpts the
     fuselage cockpit opening cleanly around `tempest-v_cockpit.glb`
     (`Y in [-1.05, +0.78]`, `|X| <= 0.430`), restores the forward Napier Sabre
     cowling deck, applies sharp-crease-preserving Catmull-Clark subdivision
     across fuselage, wings, chin radiator, fin, and tailplanes, and slices
     `FuselageFront` / `FuselageCenter` / `FuselageRear` with `DATA_TRANSFER`
     boundary normals.
  3. Separates and refines authentic Hawker Tempest Mk V Series 2 details & contract nodes:
     - Bulbous Sky Type S `Spinner` + 4-blade de Havilland `Propeller` (4.27 m dia)
       with yellow tips and machined hub collar
     - Signature Napier Sabre IIA chin radiator bath with recessed intake throat,
       central oil-cooler ring, honeycomb radiator grille, and ventral cooling exit flap
     - 12x Napier Sabre recessed side exhaust stubs (6 per side) with darkened hollow
       bores and manifold channels
     - 4x flush 20 mm Hispano Mk V wing cannon muzzles + hollow bores + subtle
       upper-wing cannon breech fairings
     - Carved RAF Interior Grey-Green main wheel wells with wing-spar ribs, retract
       jacks, and brass hydraulic lines
     - Articulated wide-track (4.88 m) Dowty levered-suspension `GearMainL/R`,
       `GearOleoL/R`, `GearWheelL/R`, inner & outer `GearDoorsL/R`, and `GearTail` /
       `GearWheelTail` at exact `aircraft.json` runway heights (`Z = -2.55`, `-1.52`)
     - Split hinged `FlapL/R`, `AileronL/R` (with trim tabs), `ElevatorL/R` (with
       trim tabs), and horn-balanced `Rudder` (preserving the dorsal fin fillet)
     - Clear flat armoured windscreen (`Canopy`) + sleek 3D-model sliding bubble
       `CanopyHood` (`CanopyHoodGlass` + `CanopyHoodFrame` + armour headrest +
       rear-view mirror) aligned strictly to `tempest-v_cockpit.glb`, plus
       `CanopyFrameLegacy` with seated 1944 RAF Tempest pilot figure
     - Port outer-wing Pitot tube, dorsal whip aerial + wire, ventral IFF whip,
       fuel filler caps, and wingtip/tail navigation lights.
  4. Packs all `airframe` surfaces into a single 4K UV atlas, bakes 2K Cycles AO
     and 4K world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`), and synthesizes
     100% original 4K PBR maps (`tempest_v_paint_albedo.png`, `tempest_v_camo_normal.png`,
     `tempest_v_camo_orm.png`, `tempest_v_camo_ao.png`) via `build_tempest_skin.py`
     (Protected ADR-0015).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_tempest.py

Fast geometry-only test (skips 4K texture bakes):
    AIRCRAFT_FAST=1 flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_tempest.py

Outputs:
    game/assets/aircraft/tempest-v/model/tempest-v_lod0.glb
    art/aircraft/tempest-v/tempest-v.blend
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

ID = "tempest-v"
SPAN = 12.50
LENGTH = 10.26

# Raw manilov.ap tempest.WRL bounds in (-X_v, Z_v, Y_v):
#   X in [-6.2448, +6.2448] (12.4896 m)
#   Y_raw in [-6.6564, +3.6016] (10.2580 m)
#   Z_raw spinner center at +2.451 m
SCALE_X = SPAN / 12.4896
SCALE_Y = LENGTH / 10.2580
SHIFT_Y = 4.600 - 3.6016 * SCALE_Y
SHIFT_Z = -2.451

# Fuselage cutaway slice planes enclosing tempest-v_cockpit.glb (Y in [-1.059, +0.862]).
FUSELAGE_CUT_FRONT_Y = 0.800
FUSELAGE_CUT_REAR_Y = -1.080

# Wide-track (16 ft / 4.88 m) Dowty levered main gear & tailwheel runway heights
# matching aircraft.json (Z_bottom = -2.55 main, -1.52 tail) at authentic wing LE / tail stations.
MAIN_WHEEL_POS = (2.44, 2.22, -2.17)  # R=0.38 m -> bottom Z = -2.55 m
MAIN_WHEEL_RADIUS = 0.380
MAIN_WHEEL_WIDTH = 0.230
TAIL_WHEEL_POS = (0.0, -4.55, -1.36)  # R=0.16 m -> bottom Z = -1.52 m
TAIL_WHEEL_RADIUS = 0.160
TAIL_WHEEL_WIDTH = 0.105

# ---------------------------------------------------------------------------
# Compatibility exports for build_tempest_cockpit.py (3D-model derived, no blueprint)
# ---------------------------------------------------------------------------

SPINNER_TIP_Y = 4.60
THRUST_Z = 0.00
WINDSCREEN_S = 3.86
CANOPY_REAR_S = 5.65

SILL_Z = 0.665

# Fuselage spine top (metres in model frame) sampled from tempest.WRL `fuz_L_L02`
_FUSELAGE_TOP_POINTS = [
    (0.67, 0.415),
    (0.82, 0.460),
    (1.04, 0.498),
    (2.00, 0.572),
    (3.37, 0.626),
    (3.68, 0.689),  # forward cowling crest Y = +0.92
    (3.82, 0.685),  # windscreen foot Y = +0.78
    (4.10, 0.656),  # windscreen bow Y = +0.50
    (4.60, 0.635),  # cockpit mid Y = 0.00
    (5.10, 0.623),  # Y = -0.50
    (5.65, 0.595),  # canopy rear Y = -1.05
    (6.14, 0.574),  # Y = -1.54
    (7.50, 0.480),
    (9.43, 0.359),
    (9.61, 0.308),
    (10.26, 0.250),
]

# Sleek low-profile teardrop canopy (~0.47 m above raw sill, peaking at +0.967 m)
# derived directly from tempest.WRL `kab_G_G01` (s = SPINNER_TIP_Y - y), aligned
# around tempest-v_cockpit.glb.
CANOPY_TOP_POINTS = [
    (3.86, 0.710),  # y = +0.74 (windscreen foot)
    (4.00, 0.818),  # y = +0.60
    (4.14, 0.930),  # y = +0.46 (windscreen bow)
    (4.25, 0.948),  # y = +0.35
    (4.45, 0.967),  # y = +0.15 (teardrop peak)
    (4.60, 0.954),  # y =  0.00
    (4.80, 0.921),  # y = -0.20
    (5.00, 0.874),  # y = -0.40
    (5.20, 0.817),  # y = -0.60
    (5.40, 0.747),  # y = -0.80
    (5.65, 0.625),  # y = -1.05 (rear taper)
]

CANOPY_WIDTH_POINTS = [
    (3.86, 0.255),
    (4.00, 0.315),
    (4.14, 0.365),
    (4.25, 0.375),
    (4.45, 0.375),
    (4.60, 0.375),
    (4.80, 0.375),
    (5.00, 0.375),
    (5.20, 0.362),
    (5.40, 0.322),
    (5.65, 0.197),
]


def _y(s: float) -> float:
    """Model Y of a station measured aft of the spinner tip."""
    return SPINNER_TIP_Y - s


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
# VRML 2.0 Importer (for verified CC BY 4.0 manilov.ap tempest.WRL)
# ---------------------------------------------------------------------------


def _parse_vrml_shapes(zip_path: str) -> dict[str, list[dict]]:
    """Decompress tempest.WRL in memory, parse VRML Transform/Shape nodes, and transform to Iron Skies frame."""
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

    def to_iron(v: Vector) -> Vector:
        return Vector((-v.x * SCALE_X, v.z * SCALE_Y + SHIFT_Y, v.y + SHIFT_Z))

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
                    to_iron(mat @ Vector((float(pts_raw[k]), float(pts_raw[k + 1]), float(pts_raw[k + 2]))))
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
    """Derive CANOPY_TOP_POINTS and CANOPY_WIDTH_POINTS directly from tempest.WRL `kab_G_G01`."""
    canopy_list = shapes.get("kab_G_G01") or shapes.get("kab_G_G09")
    if not canopy_list:
        return
    pts = [v for sh in canopy_list for v in sh["verts"]]
    if not pts:
        return
    w_max_vrml = max(abs(p.x) for p in pts)
    scale_x = max(1.18, 0.375 / max(w_max_vrml, 0.25))

    ys_sorted = sorted(set(round(p.y, 2) for p in pts))
    slices: list[tuple[float, float, float]] = []
    for yv in ys_sorted:
        ring = [p for p in pts if abs(p.y - yv) < 0.015]
        if ring:
            slices.append((yv, max(p.z for p in ring), max(abs(p.x) for p in ring)))
    if len(slices) < 2:
        return

    def _interp_slice(yq: float) -> tuple[float, float]:
        if yq <= slices[0][0]:
            return slices[0][1], slices[0][2]
        if yq >= slices[-1][0]:
            return slices[-1][1], slices[-1][2]
        for (y0, z0, w0), (y1, z1, w1) in zip(slices, slices[1:]):
            if y0 <= yq <= y1:
                t = (yq - y0) / max(1e-6, y1 - y0)
                return z0 + (z1 - z0) * t, w0 + (w1 - w0) * t
        return slices[-1][1], slices[-1][2]

    front_y = _y(WINDSCREEN_S)
    bow_y = _y(WINDSCREEN_S + 0.28)
    rear_y = _y(CANOPY_REAR_S)
    sampled_top: list[tuple[float, float]] = []
    sampled_w: list[tuple[float, float]] = []
    for (s, fallback_top), (_, fallback_w) in zip(CANOPY_TOP_POINTS, CANOPY_WIDTH_POINTS):
        y_t = _y(s)
        if y_t >= bow_y:
            u = max(0.0, min(1.0, (y_t - bow_y) / max(1e-6, front_y - bow_y)))
            y_raw = 0.720 + u * (1.040 - 0.720)
        else:
            u = max(0.0, min(1.0, (y_t - rear_y) / max(1e-6, bow_y - rear_y)))
            y_raw = -0.650 + u * (0.720 - (-0.650))
        zt, wt = _interp_slice(y_raw)
        if 4.20 <= s <= 5.55:
            sampled_top.append((s, max(FUSELAGE_TOP(y_t) + 0.03, zt + THRUST_Z)))
            w_cap = fallback_w if s <= 4.15 else 0.375
            sampled_w.append((s, max(fallback_w if s <= 4.15 else 0.180, min(w_cap, wt * scale_x))))
        else:
            sampled_top.append((s, max(fallback_top, FUSELAGE_TOP(y_t) + 0.03)))
            sampled_w.append((s, fallback_w))
    CANOPY_TOP_POINTS[:] = sampled_top
    CANOPY_WIDTH_POINTS[:] = sampled_w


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


def _surface_z(bvh: BVHTree, x: float, y: float, z_lo_fb: float = -0.88, z_hi_fb: float = -0.45) -> tuple[float, float]:
    h_lo, _, _, _ = bvh.ray_cast(Vector((x, y, -2.0)), Vector((0.0, 0.0, 1.0)), 4.0)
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
    paint_path = os.path.join(texture_dir, "tempest_v_paint_albedo.png")
    normal_path = os.path.join(texture_dir, "tempest_v_camo_normal.png")
    orm_path = os.path.join(texture_dir, "tempest_v_camo_orm.png")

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
        "tyre_tread": material("tyre_tread", (0.056, 0.053, 0.047), roughness=0.93, metallic=0.0),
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
# Fuselage sculpting & slicing around untouched tempest-v_cockpit.glb
# ---------------------------------------------------------------------------


def build_and_slice_fuselage(
    fuse_shape: dict,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[bpy.types.Object, bpy.types.Object, bpy.types.Object]:
    """Sculpt Manilov's fuselage around tempest-v_cockpit.glb, subdivide smoothly, and slice."""
    # Pre-sculpt raw fuselage vertices before Subsurf so forward cowling & cockpit sill align
    raw_obj = build_mesh_obj(
        "FuselageRaw", fuse_shape["verts"], fuse_shape["faces"],
        exterior, mats["airframe"], subsurf_levels=0, split_angle_deg=180.0,
    )

    bm = bmesh.new()
    bm.from_mesh(raw_obj.data)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    # 1. Cleanly remove Manilov's sunken cockpit tray (ONLY Y in [0.00, 0.96]) AND hidden flat nose cap
    #    while leaving the entire outer fuselage flanks & aft dorsal spine intact for Subsurf.
    drop_raw = []
    for f in bm.faces:
        c = f.calc_center_median()
        if abs(c.x) < 0.315 and 0.00 <= c.y <= 0.96 and c.z < 0.63 and not (c.y > 0.88 and c.z > 0.58):
            drop_raw.append(f)
        elif abs(c.x) < 0.32 and 0.00 <= c.y <= 0.82 and -0.02 <= c.z <= 0.54:
            drop_raw.append(f)
        elif c.y > 3.91 and f.normal.y > 0.65:
            drop_raw.append(f)
    if drop_raw:
        bmesh.ops.delete(bm, geom=drop_raw, context="FACES")

    # 2. Smoothly extend nose rim inside spinner backplate & flare cockpit flanks around CockpitStructure
    #    (CockpitStructure reaches |X|=0.430 at Y=0, |X|=0.408 at Y=+0.86 down to Z=-0.132).
    for v in bm.verts:
        p = v.co
        if p.y > 3.45:
            p.y += 0.024 * min(1.0, (p.y - 3.45) / 0.48)
        if -1.35 <= p.y <= 1.25 and -0.20 <= p.z <= 0.68 and abs(p.x) > 0.18:
            wy = 0.5 * (1.0 - math.cos(math.pi * min(1.0, max(0.0, (p.y + 1.35) / 0.45)))) if p.y < -0.90 else (
                 0.5 * (1.0 - math.cos(math.pi * min(1.0, max(0.0, (1.25 - p.y) / 0.35)))) if p.y > 0.90 else 1.0)
            wz = min(1.0, max(0.0, (p.z + 0.20) / 0.20))
            sx = 1.0 if p.x >= 0.0 else -1.0
            p.x += sx * 0.105 * wy * wz
        # Smoothly lift upper cockpit sill shoulder across [-1.15, +0.96] so Windscreen sill fairing stays enclosed
        if -1.25 <= p.y <= 0.96 and 0.16 <= abs(p.x) <= 0.54 and 0.18 <= p.z <= 0.64:
            wy_s = 0.5 * (1.0 - math.cos(math.pi * min(1.0, max(0.0, (p.y + 1.25) / 0.30)))) if p.y < -0.95 else (
                   0.5 * (1.0 - math.cos(math.pi * min(1.0, max(0.0, (0.96 - p.y) / 0.22)))) if p.y > 0.74 else 1.0)
            wx_s = max(0.0, 1.0 - abs(abs(p.x) - 0.38) / 0.18)
            p.z += 0.068 * wy_s * wx_s

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(raw_obj.data)
    bm.free()
    raw_obj.data.update()

    # Subdivide with sharp creases on nose lip & ventral tail ridge ONLY (keeps aft fuselage skin smooth!)
    bm2 = bmesh.new()
    bm2.from_mesh(raw_obj.data)
    crease_layer = bm2.edges.layers.float.new("crease_edge")
    for e in bm2.edges:
        mid = 0.5 * (e.verts[0].co + e.verts[1].co)
        if not e.is_manifold or e.calc_face_angle(0.0) > math.radians(38.0) or (mid.y < -4.20 and mid.z < -0.35):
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

    # Cleanly bisect the cockpit opening along tapered port/starboard sill lines that stay strictly
    # inboard of the tapering aft hull (|X|<=0.18 at Y=-1.05, |X|<=0.32 at Y=0..+0.96, Z > 0.45).
    def cut_half_width(yq: float) -> float:
        if yq < 0.0:
            t = max(0.0, min(1.0, (yq + 1.05) / 1.05))
            return 0.175 + (0.325 - 0.175) * t
        return 0.325

    bm3 = bmesh.new()
    bm3.from_mesh(raw_obj.data)
    # 1) Cross planes at Y=-1.05, Y=0.0, Y=+0.96
    for y_p in (-1.05, 0.0, 0.96):
        c_geom = [
            f for f in bm3.faces
            if abs(f.calc_center_median().y - y_p) < 0.45 and f.calc_center_median().z > 0.38
        ]
        if c_geom:
            sv = list({v for f in c_geom for v in f.verts})
            se = list({e for f in c_geom for e in f.edges})
            bmesh.ops.bisect_plane(bm3, geom=sv + se + c_geom, plane_co=(0.0, y_p, 0.0), plane_no=(0.0, 1.0, 0.0))
    # 2) Forward straight rails Y in [0, 0.96] at X = +-0.325
    for sx in (-1.0, 1.0):
        c_geom = [
            f for f in bm3.faces
            if -0.05 <= f.calc_center_median().y <= 1.02 and f.calc_center_median().z > 0.40
        ]
        if c_geom:
            sv = list({v for f in c_geom for v in f.verts})
            se = list({e for f in c_geom for e in f.edges})
            bmesh.ops.bisect_plane(bm3, geom=sv + se + c_geom, plane_co=(sx * 0.325, 0.0, 0.0), plane_no=(1.0, 0.0, 0.0))
    # 3) Aft tapered rails Y in [-1.05, 0.0] from (sx*0.175, -1.05) to (sx*0.325, 0.0)
    for sx in (-1.0, 1.0):
        c_geom = [
            f for f in bm3.faces
            if -1.12 <= f.calc_center_median().y <= 0.05 and f.calc_center_median().z > 0.40
        ]
        if c_geom:
            sv = list({v for f in c_geom for v in f.verts})
            se = list({e for f in c_geom for e in f.edges})
            n_vec = Vector((1.05, -sx * 0.150, 0.0)).normalized()
            bmesh.ops.bisect_plane(bm3, geom=sv + se + c_geom, plane_co=(sx * 0.325, 0.0, 0.0), plane_no=n_vec)

    bm3.faces.ensure_lookup_table()
    open_faces = [
        f for f in bm3.faces
        if -1.05 <= f.calc_center_median().y <= 0.96
        and abs(f.calc_center_median().x) < cut_half_width(f.calc_center_median().y)
        and f.calc_center_median().z > 0.44
    ]
    # Remove any leftover internal Manilov tray/bulkhead faces only in Y=[0.0, 0.85]
    open_faces.extend([
        f for f in bm3.faces
        if f not in open_faces
        and abs(f.calc_center_median().x) < 0.325
        and 0.00 <= f.calc_center_median().y <= 0.85
        and -0.02 <= f.calc_center_median().z <= 0.54
    ])
    if open_faces:
        bmesh.ops.delete(bm3, geom=open_faces, context="FACES")
    bmesh.ops.recalc_face_normals(bm3, faces=bm3.faces)
    bm3.to_mesh(raw_obj.data)
    bm3.free()
    raw_obj.data.update()

    # Build flush upper Sabre cowling bridge (Y in [0.76, 0.97]) + sill collar (Y in [-1.055, +0.775]) + rear shelf
    bvh_fus = make_bvh([raw_obj])

    def flank_xz(side_s: float, y_q: float) -> tuple[float, float]:
        cw = cut_half_width(y_q)
        hit, _, _, _ = bvh_fus.ray_cast(Vector((side_s * (cw + 0.006), y_q, 1.2)), Vector((0.0, 0.0, -1.0)), 1.4)
        if hit is not None and hit.z > 0.40:
            return hit.x, hit.z
        loc, _, _, _ = bvh_fus.find_nearest(Vector((side_s * (cw + 0.01), y_q, 0.56)), 0.35)
        if loc is not None and loc.z > 0.40:
            return loc.x, loc.z
        return side_s * cw, 0.54

    def top_z_at(x_q: float, y_q: float, fallback: float) -> float:
        hit, _, _, _ = bvh_fus.ray_cast(Vector((x_q, y_q, 1.3)), Vector((0.0, 0.0, -1.0)), 1.5)
        if hit is not None and hit.z > 0.36:
            return hit.z
        return fallback

    cowl_rings = []
    for k in range(6):
        t_c = k / 5.0
        yk = 0.72 + (0.970 - 0.72) * t_c
        z_top_nom = 0.692 - 0.008 * t_c
        xl, zl = flank_xz(-1.0, yk)
        xr, zr = flank_xz(1.0, yk)
        ring = []
        for j in range(13):
            u = -1.0 + 2.0 * j / 12.0
            x_j = xl + (xr - xl) * (j / 12.0)
            z_edge = zl if u < 0 else zr
            z_nom = (z_edge - 0.002) + (z_top_nom - z_edge) * ((1.0 - u * u) ** 0.78)
            if k >= 4:
                z_raw = top_z_at(x_j, 0.972, z_nom)
                blend = 1.0 if k == 5 else 0.55
                z_j = z_nom * (1.0 - blend) + z_raw * blend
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
        for k in range(17):
            yk = -1.055 + (0.738 - (-1.055)) * k / 16.0
            wk, _ = canopy_profile(yk)
            zk_sill = min(FUSELAGE_TOP(yk), SILL_Z + 0.02) - 0.03
            if yk > 0.46:
                t_w = (yk - 0.46) / 0.28
                x_rail = 0.365 + (0.205 - 0.365) * t_w
                z_rail = 0.626 + (0.690 - 0.626) * t_w
            else:
                x_rail = wk
                z_rail = zk_sill
            x_fl, z_fl = flank_xz(side, min(max(yk, -1.04), 0.76))
            pts_in.append((side * max(0.135, x_rail - 0.022), yk, z_rail - 0.002))
            pts_out.append((x_fl + side * 0.008, yk, min(z_fl - 0.002, z_rail - 0.004)))
        sv = pts_in + pts_out
        n_k = len(pts_in)
        sf = []
        for k in range(n_k - 1):
            q = (k, k + 1, n_k + k + 1, n_k + k)
            sf.append(q if side > 0 else q[::-1])
        skirt_parts.append(mesh_object(f"SillSkirt_{side:+.0f}", sv, sf, exterior, mats["airframe"], smooth=True))

    rear_rings = []
    for k in range(4):
        t_r = k / 3.0
        yk = -1.045 - 0.045 * t_r
        xl, zl = flank_xz(-1.0, max(yk, -1.048))
        xr, zr = flank_xz(1.0, max(yk, -1.048))
        ring = []
        for j in range(13):
            u = -1.0 + 2.0 * j / 12.0
            x_j = xl + (xr - xl) * (j / 12.0)
            z_edge = (zl if u < 0 else zr) - 0.002
            z_nom = z_edge + (0.622 - z_edge) * ((1.0 - u * u) ** 0.72)
            if k >= 2:
                z_raw = top_z_at(x_j, -1.060, z_nom)
                blend = 1.0 if k == 3 else 0.55
                z_j = z_nom * (1.0 - blend) + z_raw * blend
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
    mat: bpy.types.Material,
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
        # Also bisect span bounds if inside wing/tailplane
        for x_bound in (x_min, x_max):
            if abs(x_bound) < 6.20:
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
            aft_of_hinge = (c - plane_co).dot(plane_no) < 0.0  # plane_no points forward (+Y)
            if keep_aft:
                if not (in_band and aft_of_hinge):
                    drop.append(f)
            else:
                if in_band and aft_of_hinge:
                    drop.append(f)
        if drop:
            bmesh.ops.delete(bm, geom=drop, context="FACES")

        # Cap boundary holes along the cut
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
# Main Wheel Wells & Wing Cannon Muzzles
# ---------------------------------------------------------------------------


def _heal_vrml_wing_cavity(
    verts: list[Vector],
    faces: list[tuple[int, ...]],
) -> tuple[list[Vector], list[tuple[int, ...]]]:
    """Flatten Manilov's raw VRML stepped wheel-well cavity (|X| in [0.58, 2.36], Y in [0.98, 2.04])
    flush onto the intact smooth lower-wing airfoil surface BEFORE Subsurf and our clean wheel-well cut.
    Eliminates the protruding 15-22 cm rectangular lower-wing step and FRONT ExteriorStatic backface walls."""
    bm = bmesh.new()
    bm_verts = [bm.verts.new(v) for v in verts]
    bm.verts.ensure_lookup_table()
    seen_f: set[tuple[int, ...]] = set()
    for f in faces:
        if len(f) < 3 or len(set(f)) < 3:
            continue
        key = tuple(sorted(f))
        if key in seen_f:
            continue
        seen_f.add(key)
        try:
            bm.faces.new([bm_verts[i] for i in f])
        except ValueError:
            pass
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    # Smooth quadratic fit to the intact lower-wing airfoil skin (MAE 7.8 mm across 1,030 intact faces)
    def _z_wing_lo(ax: float, y: float) -> float:
        return (
            -0.760996
            + 0.020358 * ax
            - 0.295013 * y
            + 0.007102 * ax * ax
            - 0.014780 * ax * y
            + 0.116105 * y * y
        )

    cavity_verts = []
    for v in bm.verts:
        ax = abs(v.co.x)
        if 0.48 < ax < 2.42 and 0.85 < v.co.y < 2.08 and -0.920 < v.co.z < -0.610:
            z_target = _z_wing_lo(ax, v.co.y)
            if v.co.z > z_target:
                v.co.z = z_target
            cavity_verts.append(v)
        elif 0.46 < ax < 2.46 and 0.82 < v.co.y < 2.12 and v.co.z < -0.590:
            cavity_verts.append(v)

    if cavity_verts:
        bmesh.ops.remove_doubles(bm, verts=cavity_verts, dist=0.015)
        bmesh.ops.dissolve_degenerate(bm, dist=0.006, edges=bm.edges[:])
    bm.faces.ensure_lookup_table()
    bm.normal_update()
    # Strip any collapsed/residual vertical cliff slivers left inside the flattened cavity zone
    bad_faces = [
        f for f in bm.faces
        if f.calc_area() < 1e-6 or (
            0.48 < abs(f.calc_center_median().x) < 2.42
            and 0.85 < f.calc_center_median().y < 2.08
            and f.calc_center_median().z < -0.62
            and abs(f.normal.z) < 0.35
        )
    ]
    if bad_faces:
        bmesh.ops.delete(bm, geom=bad_faces, context="FACES")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.verts.index_update()
    out_verts = [v.co.copy() for v in bm.verts]
    out_faces = [tuple(v.index for v in f.verts) for f in bm.faces if len(f.verts) >= 3]
    bm.free()
    return out_verts, out_faces


def carve_and_build_wheel_wells(
    wings: list[bpy.types.Object],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> list[bpy.types.Object]:
    """Carve recessed RAF Interior Grey-Green Tempest V main wheel bays and add ribs/jacks/brass lines."""
    well_hw: list[bpy.types.Object] = []
    bvh_w = make_bvh(wings)

    # Wheel well: circular bay around |X|=1.15, Y=2.08, R=0.40 m + outboard leg trough |X| in [1.45, 2.04], Y in [1.95, 2.26]
    def _in_well(x: float, y: float, pad: float = 0.0) -> bool:
        ax = abs(x)
        if math.hypot(ax - 1.15, y - 2.08) < (0.40 + pad):
            return True
        if (1.45 - pad) < ax < (2.04 + pad) and abs(y - 2.10) < (0.12 + pad):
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
            if f.normal.z < -0.30 and _in_well(f.calc_center_median().x, f.calc_center_median().y, pad=-0.008)
        ]
        if del_faces:
            bmesh.ops.delete(bm, geom=del_faces, context="FACES")
        # Snap boundary vertices onto exact circle (r=0.405) & trough lips (y=1.98/2.22) so cutout has zero sawtooth jags
        bm.edges.ensure_lookup_table()
        bm.verts.ensure_lookup_table()
        for v in bm.verts:
            if not any(e.is_boundary for e in v.link_edges) or v.co.z > -0.68:
                continue
            ax = abs(v.co.x)
            sign_v = -1.0 if v.co.x < 0.0 else 1.0
            dx_c = ax - 1.15
            dy_c = v.co.y - 2.08
            r_c = math.hypot(dx_c, dy_c)
            if 0.30 < r_c < 0.50 and not (dx_c > 0.22 and 1.96 < v.co.y < 2.24):
                nx = sign_v * (1.15 + dx_c / r_c * 0.405)
                ny = 2.08 + dy_c / r_c * 0.405
                zlo_s, _ = _surface_z(bvh_w, nx, ny, z_lo_fb=-0.87, z_hi_fb=-0.52)
                v.co.x, v.co.y, v.co.z = nx, ny, zlo_s
            elif 1.44 < ax < 2.08 and 1.90 < v.co.y < 2.30:
                ny = 1.98 if v.co.y < 2.10 else 2.22
                nx = min(2.03, max(1.46, ax)) * sign_v
                zlo_s, _ = _surface_z(bvh_w, nx, ny, z_lo_fb=-0.87, z_hi_fb=-0.52)
                v.co.x, v.co.y, v.co.z = nx, ny, zlo_s
        bm.to_mesh(w_obj.data)
        bm.free()
        w_obj.data.update()

    for sign, sfx in ((-1.0, "L"), (1.0, "R")):
        cx, cy, rad = sign * 1.15, 2.08, 0.41
        zlo_c, zhi_c = _surface_z(bvh_w, cx, cy)
        bay_roof_z = min(zhi_c - 0.030, zlo_c + 0.16)

        n_seg = 24
        liner_verts, liner_faces, roof_verts, lip_verts, lip_faces = [], [], [], [], []
        for i in range(n_seg):
            ang = math.tau * i / n_seg
            px = cx + rad * math.cos(ang)
            py = cy + rad * math.sin(ang)
            zlo, zhi = _surface_z(bvh_w, px, py)
            z_bot = zlo + 0.002
            z_top = min(zhi - 0.028, max(z_bot + 0.018, zlo + 0.16))
            liner_verts.append((px, py, z_bot))
            liner_verts.append((px, py, z_top))
            roof_verts.append((px, py, z_top))

            px_i = cx + (rad - 0.014) * math.cos(ang)
            py_i = cy + (rad - 0.014) * math.sin(ang)
            px_o = cx + (rad + 0.042) * math.cos(ang)
            py_o = cy + (rad + 0.042) * math.sin(ang)
            zlo_o, _ = _surface_z(bvh_w, px_o, py_o)
            lip_verts.append((px_i, py_i, z_bot - 0.004))
            lip_verts.append((px_o, py_o, zlo_o - 0.004))

        for i in range(n_seg):
            ni = (i + 1) % n_seg
            ang_mid = math.tau * (i + 0.5) / n_seg
            px_m = cx + rad * math.cos(ang_mid)
            py_m = cy + rad * math.sin(ang_mid)
            in_gap = (
                (sign > 0 and px_m > cx + 0.20 and 1.96 < py_m < 2.24)
                or (sign < 0 and px_m < cx - 0.20 and 1.96 < py_m < 2.24)
            )
            a0, a1 = 2 * i, 2 * i + 1
            b0, b1 = 2 * ni, 2 * ni + 1
            if not in_gap:
                liner_faces.append((a0, a1, b1, b0))
                lip_faces.append((a0, b0, b1, a1))

        roof_idx = len(liner_verts)
        liner_verts.append((cx, cy, bay_roof_z + 0.004))
        liner_verts.extend(roof_verts)
        for i in range(n_seg):
            ni = (i + 1) % n_seg
            liner_faces.append((roof_idx, roof_idx + 1 + ni, roof_idx + 1 + i))

        well_hw.append(mesh_object(f"WheelWellLiner_{sfx}", liner_verts, liner_faces, exterior, mats["wheel_well"], smooth=True))
        well_hw.append(mesh_object(f"WheelWellFlange_{sfx}", lip_verts, lip_faces, exterior, mats["wheel_well_rib"], smooth=False))
        # Smooth circular rim collar around the wheel bay opening
        rim_pts = []
        for i in range(n_seg):
            ang = math.tau * i / n_seg
            px = cx + rad * math.cos(ang)
            py = cy + rad * math.sin(ang)
            zlo, _ = _surface_z(bvh_w, px, py)
            if not ((sign > 0 and px > cx + 0.20 and 1.96 < py < 2.24) or (sign < 0 and px < cx - 0.20 and 1.96 < py < 2.24)):
                rim_pts.append((px, py, zlo + 0.002))
        if len(rim_pts) >= 4:
            well_hw.append(clean_tube(f"WheelWellRim_{sfx}", rim_pts, 0.012, exterior, mats["wheel_well_rib"], resolution=1))

        # Outboard leg trough: aligned cleanly to _in_well (|X| in [1.45, 2.02], Y in [1.98, 2.22])
        # with inward/downward-facing Interior Grey-Green ceiling & walls tucked strictly inside wing!
        tx0, tx1 = sign * 1.45, sign * 2.02
        ty0, ty1 = 1.98, 2.22
        n_tx = 6
        t_bot_f, t_bot_a, t_top_f, t_top_a = [], [], [], []
        for k in range(n_tx):
            f_x = k / (n_tx - 1)
            px = tx0 + (tx1 - tx0) * f_x
            zlo_a, zhi_a = _surface_z(bvh_w, px, ty0, z_lo_fb=-0.87, z_hi_fb=-0.52)
            zlo_f, zhi_f = _surface_z(bvh_w, px, ty1, z_lo_fb=-0.87, z_hi_fb=-0.52)
            z_lip_a = zlo_a + 0.003
            z_lip_f = zlo_f + 0.003
            z_ceil = min(zhi_a, zhi_f) - 0.030
            z_ceil = max(max(z_lip_a, z_lip_f) + 0.045, min(z_ceil, min(z_lip_a, z_lip_f) + 0.165))
            t_bot_a.append((px, ty0, z_lip_a))
            t_bot_f.append((px, ty1, z_lip_f))
            t_top_a.append((px, ty0, z_ceil))
            t_top_f.append((px, ty1, z_ceil))
        t_verts = t_bot_a + t_bot_f + t_top_a + t_top_f
        t_faces = []
        for k in range(n_tx - 1):
            ba0, ba1 = k, k + 1
            bf0, bf1 = n_tx + k, n_tx + k + 1
            ta0, ta1 = 2 * n_tx + k, 2 * n_tx + k + 1
            tf0, tf1 = 3 * n_tx + k, 3 * n_tx + k + 1
            # Winding faces INWARD/DOWNWARD into the open trough so Interior Grey-Green lights cleanly
            q_ceil = (ta0, ta1, tf1, tf0)
            q_aft = (ba0, ba1, ta1, ta0)
            q_fwd = (bf0, tf0, tf1, bf1)
            if sign < 0:
                q_ceil, q_aft, q_fwd = q_ceil[::-1], q_aft[::-1], q_fwd[::-1]
            t_faces.extend([q_ceil, q_aft, q_fwd])
        end_k = n_tx - 1
        q_out = (end_k, n_tx + end_k, 3 * n_tx + end_k, 2 * n_tx + end_k)
        t_faces.append(q_out if sign > 0 else q_out[::-1])
        t_mesh = bpy.data.meshes.new(f"WheelWellTrough_{sfx}")
        t_mesh.from_pydata(t_verts, [], t_faces)
        t_mesh.update()
        t_obj = bpy.data.objects.new(f"WheelWellTrough_{sfx}", t_mesh)
        exterior.objects.link(t_obj)
        t_mesh.materials.append(mats["wheel_well"])
        well_hw.append(t_obj)
        # Flush rim strips framing the forward & aft trough edges cleanly
        for y_edge in (ty0, ty1):
            r_pts = [(tx0 + (tx1 - tx0) * k / (n_tx - 1), y_edge, _surface_z(bvh_w, tx0 + (tx1 - tx0) * k / (n_tx - 1), y_edge, z_lo_fb=-0.87)[0] - 0.002) for k in range(n_tx)]
            well_hw.append(clean_tube(f"TroughRim_{sfx}_{y_edge:.2f}", r_pts, 0.011, exterior, mats["wheel_well_rib"], resolution=1))

        # Structural ribs, hydraulic retract jack & brass lines tucked strictly inside recessed bay
        for rx_off in (-0.16, 0.0, 0.16):
            rx = cx + sign * rx_off
            half_rib = math.sqrt(max(0.01, (rad - 0.06) ** 2 - rx_off * rx_off))
            _, zhi_r = _surface_z(bvh_w, rx, cy)
            well_hw.append(box(f"WellRib_{sfx}_{rx_off:+.2f}", (rx, cy, zhi_r - 0.056), (0.012, half_rib * 1.15, 0.022), exterior, mats["wheel_well_rib"]))

        def _trough_z(xq: float, yq: float) -> float:
            zlo_q, zhi_q = _surface_z(bvh_w, xq, yq, z_lo_fb=-0.87, z_hi_fb=-0.52)
            return min(zhi_q - 0.045, zlo_q + 0.095)

        j_a = (sign * 1.94, 2.12, _trough_z(sign * 1.94, 2.12))
        j_m = (sign * 1.65, 2.10, _trough_z(sign * 1.65, 2.10))
        j_b = (sign * 1.38, 2.08, _trough_z(sign * 1.38, 2.08))
        well_hw.append(cylinder_between(f"RetractJackBody_{sfx}", j_a, j_m, 0.016, exterior, mats["wheel_well_rib"], vertices=10))
        well_hw.append(cylinder_between(f"RetractJackRod_{sfx}", j_m, j_b, 0.009, exterior, mats["chrome"], vertices=10))
        hyd_pts = [
            (sign * 1.92, 2.04, _trough_z(sign * 1.92, 2.04) + 0.015),
            (sign * 1.56, 2.04, _trough_z(sign * 1.56, 2.04) + 0.015),
            (sign * 1.18, 2.02, _trough_z(sign * 1.18, 2.02) + 0.010),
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
    sp_v_fixed = [Vector((v.x - sp_cx, v.y - 0.006, v.z - sp_cz)) for v in sp_v]
    spinner_obj = build_mesh_obj(
        "Spinner", sp_v_fixed, sp_shape["faces"], exterior, mats["airframe"],
        subsurf_levels=1, crease_angle_deg=45.0, decimate_ratio=0.55, split_angle_deg=48.0,
    )
    set_part_tag(spinner_obj, 3)

    # Dark recessed shadow collar between spinner backplate and fuselage nose ring
    sp_back_y = min(v.y for v in sp_v_fixed)
    collar = cylinder(
        "SpinnerCollar", (0.0, sp_back_y + 0.014, 0.0), 0.420, 0.036,
        exterior, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=32,
    )

    # 4-blade de Havilland propeller (4.27 m diameter, R = 2.135 m) rotated into X-configuration (45 deg)
    prop_pivot = Vector((0.0, 4.13, 0.0))
    prop_empty = empty("Propeller", prop_pivot, exterior)

    blade_src = shapes["Group01/vint/Cylinder77"][0]
    b_raw_v = blade_src["verts"]
    # Find blade center at root & axis along -Z in raw coordinates
    bx_mid = 0.5 * (min(v.x for v in b_raw_v) + max(v.x for v in b_raw_v))
    by_mid = 0.5 * (min(v.y for v in b_raw_v) + max(v.y for v in b_raw_v))
    b_tip_z = min(v.z for v in b_raw_v)
    r_scale = 2.135 / max(abs(b_tip_z), 0.5)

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
        # Split outer 10 cm tip for yellow warning band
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
# Chin Radiator Bath, 12x Sabre Exhausts & 4x 20mm Hispano Mk V Cannons
# ---------------------------------------------------------------------------


def build_chin_radiator_and_sabre_details(
    shapes: dict[str, list[dict]],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[list[bpy.types.Object], list[bpy.types.Object]]:
    af_parts: list[bpy.types.Object] = []
    hw_parts: list[bpy.types.Object] = []

    # 1. Napier Sabre IIA Chin Radiator Bath (`rad_D_D02`)
    rad_shape = shapes["rad_D_D02"][0]
    rad_obj = build_mesh_obj(
        "ChinRadiator", rad_shape["verts"], rad_shape["faces"], exterior, mats["airframe"],
        subsurf_levels=1, crease_angle_deg=35.0, decimate_ratio=0.52, split_angle_deg=42.0,
    )
    set_part_tag(rad_obj, 0)
    af_parts.append(rad_obj)

    # Recessed intake cavity, central circular oil-cooler core & honeycomb coolant grille
    rad_center_z = -0.82
    hw_parts.append(cylinder("RadIntakeBack", (0.0, 3.63, rad_center_z), 0.34, 0.04, exterior, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=28))
    hw_parts.append(cylinder("OilCoolerRing", (0.0, 3.67, rad_center_z), 0.145, 0.035, exterior, mats["metal_strut"], axis=(0.0, 1.0, 0.0), vertices=24))
    hw_parts.append(cylinder("OilCoolerCore", (0.0, 3.675, rad_center_z), 0.125, 0.032, exterior, mats["dark"], axis=(0.0, 1.0, 0.0), vertices=20))
    for i in range(-3, 4):
        hw_parts.append(box(f"RadLouvreV_{i}", (i * 0.075, 3.66, rad_center_z), (0.008, 0.03, 0.44), exterior, mats["metal_strut"]))
    for j in range(-2, 3):
        hw_parts.append(box(f"RadLouvreH_{j}", (0.0, 3.66, rad_center_z + j * 0.08), (0.50, 0.03, 0.008), exterior, mats["metal_strut"]))

    # Ventral cooling exit flap + dark exit recess at aft end of chin bath
    hw_parts.append(box("RadExitRecess", (0.0, 2.36, -0.96), (0.38, 0.22, 0.05), exterior, mats["exhaust_bore"]))
    exit_flap = box("RadiatorExitFlap", (0.0, 2.32, -1.03), (0.40, 0.20, 0.018), exterior, mats["airframe"], rotation=(math.radians(14.0), 0.0, 0.0))
    set_part_tag(exit_flap, 0)
    af_parts.append(exit_flap)

    # 2. 12x Napier Sabre Recessed Side Exhaust Stubs (`Line18`, `Line32`)
    # Spec 0140 (JN802 & CH 14095): raise donor stubs +4.5 cm so the row straddles the z = 0.00 thrust line
    # cleanly inside the recessed cowling trough (z = -0.078..+0.099, mid +0.010 vs JN802 +0.005).
    exhaust_dz = 0.045
    for key in ("Line18", "Line32"):
        for idx, ex_sh in enumerate(shapes[key]):
            ex_verts = [Vector((v.x, v.y, v.z + exhaust_dz)) for v in ex_sh["verts"]]
            ex_obj = build_mesh_obj(
                f"ExhaustBank_{key}_{idx}", ex_verts, ex_sh["faces"], exterior, mats["hot_steel"],
                split_angle_deg=44.0,
            )
            hw_parts.append(ex_obj)
            # Determine side and stub Y stations to add darkened hollow exhaust bores + backing trough
            xs = [v.x for v in ex_verts]
            side = 1.0 if sum(xs) > 0 else -1.0
            hw_parts.append(box(f"ExhaustTrough_{key}", (side * 0.495, 2.99, -0.035 + exhaust_dz), (0.035, 1.15, 0.11), exterior, mats["exhaust_bore"]))
            for s_idx in range(6):
                sy = 3.43 - s_idx * 0.195
                hw_parts.append(cylinder(
                    f"ExhaustBore_{key}_{s_idx}",
                    (side * 0.615, sy - 0.04, -0.055 + exhaust_dz),
                    0.022, 0.024, exterior, mats["exhaust_bore"],
                    axis=(side * 0.4, -0.85, -0.25), vertices=10,
                ))

    # 3. 4x Flush 20 mm Hispano Mk V Wing Cannon Muzzles (`Cylinder142`, `Cylinder152`) + Breech Blisters (`Sphere08`, `Sphere09`)
    for key in ("Cylinder142", "Cylinder152"):
        for idx, c_sh in enumerate(shapes[key]):
            c_obj = build_mesh_obj(f"CannonFairing_{key}_{idx}", c_sh["verts"], c_sh["faces"], exterior, mats["gun_metal"], split_angle_deg=40.0)
            hw_parts.append(c_obj)
            # Find the two cannon muzzle positions on this wing
            side = -1.0 if sum(v.x for v in c_sh["verts"]) < 0 else 1.0
            for g_idx, gx in enumerate((2.55, 2.78)):
                gy = 2.57 if gx < 2.65 else 2.55
                gz = -0.695
                hw_parts.append(cylinder_between(f"CannonBarrel_{key}_{g_idx}", (side * gx, gy - 0.22, gz), (side * gx, gy + 0.02, gz), 0.020, exterior, mats["gun_metal"], vertices=12))
                hw_parts.append(cylinder(f"CannonBore_{key}_{g_idx}", (side * gx, gy + 0.022, gz), 0.011, 0.012, exterior, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=10))

    for key in ("Sphere08", "Sphere09"):
        for idx, b_sh in enumerate(shapes[key]):
            blister = build_mesh_obj(f"CannonBlister_{key}_{idx}", b_sh["verts"], b_sh["faces"], exterior, mats["airframe"], subsurf_levels=0, split_angle_deg=44.0)
            set_part_tag(blister, 1)
            af_parts.append(blister)

    return af_parts, hw_parts


# ---------------------------------------------------------------------------
# Clear Armoured Windscreen & Framed Bubble Canopy (`Canopy` + `CanopyHood`)
# ---------------------------------------------------------------------------


def build_tempest_canopy(
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> None:
    """Build clear flat-armoured-windscreen + blown bubble canopy aligned strictly to tempest-v_cockpit.glb."""
    count = 49
    front_y = _y(WINDSCREEN_S)          # +0.780
    bow_y = _y(WINDSCREEN_S + 0.28)     # +0.500
    rear_y = _y(CANOPY_REAR_S)          # -1.050

    def _section(y: float) -> list[tuple[float, float, float]]:
        width, top = canopy_profile(y)
        base = min(FUSELAGE_TOP(y), SILL_Z + 0.02) - 0.03
        return canopy_ring(y, width, top, base=base, count=count)

    # 1. Fixed Windscreen (`Canopy`): flat armoured front pane + curved quarter panes + frame + mirror
    bow_ring = _section(bow_y)
    front_ring = _section(front_y)

    def _near_x(ring, x_target):
        return min(ring, key=lambda p: abs(p[0] - x_target))

    fl = _near_x(front_ring, -0.205)
    fr = _near_x(front_ring, +0.205)
    bl = _near_x(bow_ring, -0.158)
    br = _near_x(bow_ring, +0.158)

    wind_verts = [fl, fr, br, bl]
    wind_faces = [(0, 1, 2, 3)]

    # Curved quarter panes matching QuarterPanes in build_tempest_cockpit.py
    for s in (-1.0, 1.0):
        top_pt = Vector(br if s > 0 else bl)
        foot_pt = Vector(fr if s > 0 else fl)
        ribs = []
        for k in range(13):
            t = k / 12.0
            y_k = foot_pt.y + (top_pt.y - foot_pt.y) * t
            w_k, c_k = canopy_profile(y_k)
            b_k = min(FUSELAGE_TOP(y_k), SILL_Z + 0.02) - 0.03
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

    # Windscreen structural framing (parented to Canopy so hidden in cockpit view)
    wf_parts = []
    wf_corners = [fl, fr, br, bl]
    for i in range(4):
        wf_parts.append(cylinder_between(f"WindArmourFrame_{i}", wf_corners[i], wf_corners[(i + 1) % 4], 0.015, exterior, mats["airframe"], vertices=10))
    for s in (-1.0, 1.0):
        foot_pt = fr if s > 0 else fl
        sill_bow = bow_ring[0] if s > 0 else bow_ring[-1]
        sh_pt = br if s > 0 else bl
        wf_parts.append(cylinder_between(f"WindQuarterSill_{s:+.0f}", foot_pt, sill_bow, 0.015, exterior, mats["airframe"], vertices=10))
        wf_parts.append(cylinder_between(f"WindQuarterArch_{s:+.0f}", sill_bow, sh_pt, 0.014, exterior, mats["airframe"], vertices=10))
    # Rear-view mirror blister on top of windscreen bow
    bow_top = canopy_profile(bow_y)[1]
    wf_parts.append(box("WindscreenMirror", (0.0, bow_y - 0.01, bow_top + 0.012), (0.10, 0.050, 0.036), exterior, mats["airframe"], rotation=(math.radians(-10.0), 0.0, 0.0)))
    # Rear solid spine fairing behind bubble hood (Y in [-1.14, -1.05])
    rear_ring = _section(rear_y)
    rear_end = [(x * 0.92, -1.14, min(z, 0.61)) for x, _, z in rear_ring]
    wf_parts.append(loft("CanopyRearFairing", [rear_ring, rear_end], exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=36.0))

    wind_frame = join_meshes("WindscreenFrame", wf_parts, exterior)
    set_part_tag(wind_frame, 4)
    repivot_and_parent(wind_frame, Vector((0.0, 0.0, 0.0)), canopy_obj)

    # 2. Sliding Bubble Canopy Hood (`CanopyHood` -> `CanopyHoodGlass` + `CanopyHoodFrame`)
    hood_pivot = Vector((0.0, bow_y, 0.62))
    canopy_hood = empty("CanopyHood", hood_pivot, exterior)
    parent_keep(canopy_hood, canopy_obj)

    ys_hood = [rear_y + (bow_y - rear_y) * i / 14.0 for i in range(15)]
    hood_rings = [_section(y) for y in ys_hood]
    rear_hub_z = min(FUSELAGE_TOP(rear_y), SILL_Z + 0.02) - 0.03
    hood_verts = [v for ring in hood_rings for v in ring] + [(0.0, rear_y, rear_hub_z)]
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
        clean_tube("HoodFrontBow", _section(bow_y), 0.014, exterior, mats["airframe"], resolution=1),
        clean_tube("HoodRearBow", _section(rear_y), 0.013, exterior, mats["airframe"], resolution=1),
    ]
    for s in (-1.0, 1.0):
        idx = 0 if s > 0 else -1
        pts = [r[idx] for r in hood_rings]
        hf_parts.append(clean_tube(f"HoodSlideRail_{s:+.0f}", pts, 0.015, exterior, mats["airframe"], resolution=1))

    hood_frame = join_meshes("CanopyHoodFrame", hf_parts, exterior)
    set_part_tag(hood_frame, 4)
    repivot_and_parent(hood_frame, hood_pivot, canopy_hood)


def build_exterior_cockpit_legacy(mats: dict[str, bpy.types.Material], exterior: bpy.types.Collection) -> bpy.types.Object:
    """Exterior cockpit tub, seat, Gyro sight, panel & seated 1944 RAF pilot (hidden in hero view)."""
    parts = [
        box("ExtCockpitFloor", (0.0, -0.05, -0.06), (0.64, 1.45, 0.04), exterior, mats["interior"]),
        box("ExtCockpitWallL", (-0.33, -0.05, 0.21), (0.04, 1.45, 0.50), exterior, mats["interior"]),
        box("ExtCockpitWallR", (0.33, -0.05, 0.21), (0.04, 1.45, 0.50), exterior, mats["interior"]),
        box("ExtCockpitRear", (0.0, -0.78, 0.22), (0.62, 0.05, 0.52), exterior, mats["interior"]),
        box("ExtCockpitFront", (0.0, 0.72, 0.24), (0.62, 0.05, 0.54), exterior, mats["interior"]),
        box("ExtCoamingFront", (0.0, 0.68, 0.58), (0.56, 0.14, 0.06), exterior, mats["cockpit_dark"], rotation=(math.radians(-10.0), 0.0, 0.0)),
        box("ExtCoamingL", (-0.32, -0.05, 0.46), (0.045, 1.40, 0.04), exterior, mats["leather"]),
        box("ExtCoamingR", (0.32, -0.05, 0.46), (0.045, 1.40, 0.04), exterior, mats["leather"]),
        box("ExtPanel", (0.0, 0.62, 0.42), (0.50, 0.04, 0.36), exterior, mats["cockpit_dark"], rotation=(math.radians(-8.0), 0.0, 0.0)),
        box("ExtSeatPan", (0.0, -0.18, 0.06), (0.38, 0.34, 0.07), exterior, mats["interior"]),
        box("ExtSeatBack", (0.0, -0.35, 0.28), (0.38, 0.05, 0.40), exterior, mats["interior"], rotation=(math.radians(9.0), 0.0, 0.0)),
        box("ExtHeadArmour", (0.0, -0.41, 0.44), (0.36, 0.028, 0.34), exterior, mats["cockpit_dark"], rotation=(math.radians(8.0), 0.0, 0.0)),
        box("ExtHeadPad", (0.0, -0.38, 0.56), (0.16, 0.07, 0.10), exterior, mats["leather"]),
        box("ExtGyroBase", (0.0, 0.50, 0.64), (0.14, 0.16, 0.09), exterior, mats["cockpit_dark"]),
        box("ExtGyroGlass", (0.0, 0.45, 0.73), (0.13, 0.008, 0.10), exterior, mats["glass"], rotation=(math.radians(32.0), 0.0, 0.0)),
        cylinder_between("ExtStick", (0.0, 0.26, -0.02), (0.0, 0.22, 0.30), 0.020, exterior, mats["cockpit_dark"], vertices=10),
    ]
    for side in (-1.0, 1.0):
        parts.append(box(f"ExtHarness_{side:+.0f}", (side * 0.10, -0.28, 0.32), (0.042, 0.022, 0.36), exterior, mats["harness"], rotation=(math.radians(14.0), 0.0, 0.0)))

    # Seated 1944 RAF Tempest V Pilot Figure (aligned to hero eye +0.020 m inside teardrop canopy)
    parts.append(clean_tube("PilotTorso", [(0.0, -0.22, 0.11), (0.0, -0.24, 0.32), (0.0, -0.25, 0.52)], 0.145, exterior, mats["pilot_suit"], resolution=1))
    parts.append(box("PilotShoulders", (0.0, -0.25, 0.50), (0.36, 0.16, 0.11), exterior, mats["pilot_suit"]))
    parts.append(box("PilotMaeWestCollar", (0.0, -0.23, 0.56), (0.22, 0.16, 0.06), exterior, mats["pilot_mae_west"]))
    for s in (-1.0, 1.0):
        parts.append(box(f"PilotMaeWestLobe_{s:+.0f}", (s * 0.082, -0.15, 0.37), (0.105, 0.085, 0.23), exterior, mats["pilot_mae_west"], rotation=(math.radians(-6.0), 0.0, 0.0)))
        parts.append(box(f"PilotHarness_{s:+.0f}", (s * 0.088, -0.13, 0.37), (0.035, 0.025, 0.32), exterior, mats["harness"], rotation=(math.radians(-6.0), 0.0, 0.0)))
        parts.append(cylinder_between(f"PilotThigh_{s:+.0f}", (s * 0.10, -0.18, 0.12), (s * 0.11, 0.12, 0.10), 0.064, exterior, mats["pilot_suit"], vertices=10))
        parts.append(cylinder_between(f"PilotShin_{s:+.0f}", (s * 0.11, 0.12, 0.10), (s * 0.11, 0.38, 0.00), 0.050, exterior, mats["pilot_suit"], vertices=10))
    parts.append(cylinder_between("PilotArmR_Upper", (0.17, -0.23, 0.49), (0.15, -0.01, 0.32), 0.045, exterior, mats["pilot_suit"], vertices=10))
    parts.append(cylinder_between("PilotArmR_Fore", (0.15, -0.01, 0.32), (0.03, 0.24, 0.30), 0.038, exterior, mats["pilot_suit"], vertices=10))
    parts.append(cylinder("PilotGloveR", (0.02, 0.24, 0.30), 0.036, 0.07, exterior, mats["leather"], axis=(0.0, 1.0, 0.0), vertices=10))
    parts.append(cylinder_between("PilotArmL_Upper", (-0.17, -0.23, 0.49), (-0.23, -0.02, 0.33), 0.045, exterior, mats["pilot_suit"], vertices=10))
    parts.append(cylinder_between("PilotArmL_Fore", (-0.23, -0.02, 0.33), (-0.27, 0.24, 0.36), 0.038, exterior, mats["pilot_suit"], vertices=10))
    parts.append(cylinder("PilotGloveL", (-0.27, 0.24, 0.36), 0.035, 0.07, exterior, mats["leather"], axis=(0.0, 1.0, 0.0), vertices=10))
    parts.append(cylinder("PilotScarf", (0.0, -0.24, 0.58), 0.078, 0.055, exterior, mats["pilot_scarf"], axis=(0.0, 0.0, 1.0), vertices=14))
    parts.append(cylinder("PilotNeck", (0.0, -0.23, 0.62), 0.052, 0.060, exterior, mats["pilot_skin"], axis=(0.0, 0.0, 1.0), vertices=12))
    head_rings = []
    for hz, rx, ry in (
        (0.625, 0.070, 0.082), (0.670, 0.092, 0.105), (0.720, 0.096, 0.112),
        (0.768, 0.086, 0.102), (0.802, 0.056, 0.068), (0.816, 0.020, 0.025),
    ):
        head_rings.append([(rx * math.cos(a), -0.20 + ry * math.sin(a), hz) for a in (math.tau * i / 16 for i in range(16))])
    parts.append(loft("PilotHelmet", head_rings, exterior, mats["leather"], cap_start=True, cap_end=True, split_angle_deg=45.0))
    for s in (-1.0, 1.0):
        parts.append(cylinder(f"PilotGoggleLens_{s:+.0f}", (s * 0.030, -0.098, 0.735), 0.021, 0.022, exterior, mats["cockpit_dark"], axis=(0.0, 1.0, 0.0), vertices=12))
    parts.append(loft("PilotOxygenMask", [
        [(0.042 * math.cos(a), -0.098, 0.668 + 0.040 * math.sin(a)) for a in (math.tau * i / 12 for i in range(12))],
        [(0.026 * math.cos(a), -0.055, 0.656 + 0.024 * math.sin(a)) for a in (math.tau * i / 12 for i in range(12))],
    ], exterior, mats["cockpit_dark"], cap_start=True, cap_end=True, split_angle_deg=45.0))
    parts.append(clean_tube("PilotOxyHose", [(0.0, -0.060, 0.650), (0.04, -0.060, 0.54), (0.06, -0.11, 0.44)], 0.011, exterior, mats["cockpit_dark"], resolution=1))
    return join_meshes("CanopyFrameLegacy", parts, exterior)


def build_fallback_cockpit(cockpit: bpy.types.Collection, mats: dict[str, bpy.types.Material]) -> None:
    """Minimal fallback CockpitInterior + Needle* contract nodes for headless/no-hero runs."""
    root = empty("CockpitInterior", (0.0, 0.0, 0.0), cockpit)
    parts = [
        box("FallbackFloor", (0.0, -0.05, -0.06), (0.64, 1.40, 0.04), cockpit, mats["interior"]),
        box("FallbackPanel", (0.0, 0.62, 0.42), (0.50, 0.04, 0.36), cockpit, mats["cockpit_dark"], rotation=(math.radians(-8.0), 0.0, 0.0)),
        box("FallbackSeat", (0.0, -0.35, 0.22), (0.38, 0.34, 0.38), cockpit, mats["interior"]),
    ]
    static_mesh = join_meshes("CockpitStatic", parts, cockpit)
    parent_keep(static_mesh, root)

    needle_names = (
        "NeedleAirspeed", "NeedleAltimeter", "NeedleRpm",
        "NeedleManifold", "NeedleCoolant", "NeedleFuel", "NeedleOil",
    )
    for idx, name in enumerate(needle_names):
        x = (-1.5 + (idx % 4)) * 0.10
        z = 0.50 - (idx // 4) * 0.115
        n_obj = gauge_needle(name, (x, 0.59, z), 0.036, cockpit, mats["needle"])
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
    """Build Tempest Mk V 16-ft wide-track Dowty levered main gear + contoured doors + tailwheel."""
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
        """Loft a beveled, smoothly cambered aerodynamic gear fairing door across (x, y_fwd, y_aft, z, bulge)."""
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
        pivot = Vector((side * 2.00, 2.06, -0.68))
        gear_empty = empty(f"GearMain{suffix}", pivot, exterior)

        wheel_center = Vector((side * MAIN_WHEEL_POS[0], MAIN_WHEEL_POS[1], MAIN_WHEEL_POS[2]))
        knuckle = Vector((side * 2.26, 2.20, -1.78))
        oleo_top = Vector((side * 2.15, 2.14, -1.35))
        axle_in = Vector((side * 2.30, MAIN_WHEEL_POS[1], MAIN_WHEEL_POS[2]))

        upper_parts = [
            cylinder_between(f"GearUpperLeg_{suffix}", pivot, oleo_top, 0.056, exterior, mats["metal_strut"], vertices=16),
            cylinder_between(f"GearRetractBrace_{suffix}", Vector((side * 1.38, 2.02, -0.78)), pivot + (oleo_top - pivot) * 0.52, 0.024, exterior, mats["metal_strut"], vertices=10),
            cylinder_between(f"GearOleoCollar_{suffix}", pivot + (oleo_top - pivot) * 0.90, oleo_top, 0.062, exterior, mats["dark"], vertices=16),
            cylinder_between(f"ScissorUpper_{suffix}", oleo_top + Vector((0.0, -0.055, 0.0)), knuckle + Vector((0.0, -0.09, 0.0)), 0.012, exterior, mats["metal_strut"], vertices=8),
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
            (0.06, 0.165, -0.175, 0.65),
            (0.30, 0.155, -0.160, 1.00),
            (0.60, 0.135, -0.135, 1.05),
            (0.84, 0.120, -0.110, 0.90),
            (0.96, 0.095, -0.088, 0.55),
        ):
            pt = pivot + leg_vec * frac + Vector((side * 0.055, 0.0, 0.0))
            od_stations.append((pt.x, pt.y + y_fwd_off, pt.y + y_aft_off, pt.z, bulge))
        outer_door = build_cambered_door(f"GearOuterDoor_{suffix}", side, od_stations, camber=0.020, thickness=0.014)

        id_stations = [
            (side * 0.720, 2.34, 1.82, -0.84, 0.50),
            (side * 0.735, 2.32, 1.85, -0.94, 1.00),
            (side * 0.745, 2.29, 1.88, -1.03, 0.95),
            (side * 0.750, 2.26, 1.91, -1.10, 0.55),
        ]
        inner_door = build_cambered_door(f"GearInnerDoor_{suffix}", side, id_stations, camber=0.016, thickness=0.014)
        doors_joined = join_meshes(f"GearDoors{suffix}", [outer_door, inner_door], exterior)
        set_part_tag(doors_joined, 6)
        repivot_and_parent(doors_joined, pivot, gear_empty)

        # Lower sliding chrome oleo piston + Dowty levered trailing-link fork + axle (`GearOleoL/R`)
        oleo_empty = empty(f"GearOleo{suffix}", wheel_center, exterior)
        parent_keep(oleo_empty, gear_empty)
        lower_parts = [
            cylinder_between(f"OleoChrome_{suffix}", oleo_top, knuckle, 0.038, exterior, mats["chrome"], vertices=16),
            cylinder_between(f"LeverLink_{suffix}", knuckle, axle_in, 0.034, exterior, mats["metal_strut"], vertices=14),
            cylinder_between(f"GearAxle_{suffix}", axle_in, wheel_center, 0.036, exterior, mats["metal_strut"], vertices=12),
            cylinder_between(f"ScissorLower_{suffix}", knuckle + Vector((0.0, -0.09, 0.0)), axle_in + Vector((0.0, -0.04, 0.04)), 0.012, exterior, mats["metal_strut"], vertices=8),
        ]
        oleo_mesh = join_meshes(f"GearOleoPiston{suffix}", lower_parts, exterior)
        repivot_and_parent(oleo_mesh, wheel_center, oleo_empty)

        # Scaled 30x9 in Dunlop main tyre + 4-spoke hub (`GearWheelL/R`)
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
        hub_obj = cylinder(f"GearHub_{suffix}", wheel_center, 0.185, MAIN_WHEEL_WIDTH * 0.92, exterior, mats["metal_hub"], axis=(1.0, 0.0, 0.0), vertices=24)
        wheel_parts = [tyre_obj, hub_obj]
        # 4-spoke Tempest wheel hub detail
        for sp_k in range(4):
            ang_s = sp_k * math.pi * 0.5 + math.radians(45.0)
            p_a = wheel_center + Vector((side * 0.095, 0.04 * math.cos(ang_s), 0.04 * math.sin(ang_s)))
            p_b = wheel_center + Vector((side * 0.095, 0.165 * math.cos(ang_s), 0.165 * math.sin(ang_s)))
            wheel_parts.append(cylinder_between(f"HubSpoke_{suffix}_{sp_k}", p_a, p_b, 0.015, exterior, mats["dark"], vertices=8))

        wheel_mesh = join_meshes(f"GearTyreHub{suffix}", wheel_parts, exterior)
        repivot_and_parent(wheel_mesh, wheel_center, wheel_empty)

    # Tail Landing Gear (`GearTail` -> `GearAssemblyTail` + `GearWheelTail`) — exact Z_min = -1.520 m
    # Sculpted castoring leg with leather dust gaiter, diagonal drag brace, chrome oleo damper,
    # and BVH-flush belly clamshell doors (zero sky gap, no naked spindly stilt!).
    def rear_belly_z(xq: float, yq: float) -> float:
        hit, _, _, _ = bvh_rear.ray_cast(Vector((xq, yq, -2.0)), Vector((0.0, 0.0, 1.0)), 3.0)
        return hit.z if hit is not None else -0.38

    tail_pivot = Vector((0.0, -4.44, rear_belly_z(0.0, -4.44) + 0.05))
    tail_empty = empty("GearTail", tail_pivot, exterior)
    tw_rad = 0.180
    tail_wheel_center = Vector((0.0, -4.54, -1.520 + tw_rad))  # Z = -1.340, R = 0.180 -> Z_min = -1.520 exact
    gaiter_bot = Vector((0.0, -4.48, -0.84))
    tail_fork_top = Vector((0.0, -4.51, -1.14))

    tail_parts = [
        loft("GearTailGaiter", [
            [(0.068 * math.cos(a), tail_pivot.y + 0.088 * math.sin(a), tail_pivot.z) for a in (math.tau * i / 14 for i in range(14))],
            [(0.058 * math.cos(a), -4.46 + 0.072 * math.sin(a), -0.60) for a in (math.tau * i / 14 for i in range(14))],
            [(0.044 * math.cos(a), gaiter_bot.y + 0.050 * math.sin(a), gaiter_bot.z) for a in (math.tau * i / 14 for i in range(14))],
        ], exterior, mats["dark"], cap_start=True, cap_end=True, split_angle_deg=45.0),
        cylinder_between("GearTailDragBrace", (0.0, -4.24, rear_belly_z(0.0, -4.24) + 0.04), (0.0, -4.48, -0.86), 0.022, exterior, mats["metal_strut"], vertices=10),
        cylinder_between("GearTailOleoChrome", gaiter_bot, tail_fork_top, 0.028, exterior, mats["chrome"], vertices=14),
        cylinder_between("GearTailForkBridge", (-0.064, -4.51, -1.14), (0.064, -4.51, -1.14), 0.024, exterior, mats["metal_strut"], vertices=10),
        cylinder_between("GearTailForkL", (-0.064, -4.51, -1.14), (-0.064, tail_wheel_center.y, tail_wheel_center.z), 0.016, exterior, mats["metal_strut"], vertices=10),
        cylinder_between("GearTailForkR", (0.064, -4.51, -1.14), (0.064, tail_wheel_center.y, tail_wheel_center.z), 0.016, exterior, mats["metal_strut"], vertices=10),
        cylinder_between("GearTailAxle", (-0.070, tail_wheel_center.y, tail_wheel_center.z), (0.070, tail_wheel_center.y, tail_wheel_center.z), 0.018, exterior, mats["metal_strut"], vertices=10),
    ]
    for side in (-1.0, 1.0):
        td_rings = []
        for yk in (-4.58, -4.49, -4.39, -4.29):
            zb = rear_belly_z(side * 0.045, yk)
            z_hinge = zb + 0.025
            z_lip = zb - 0.125
            x_h = side * 0.044
            x_l = side * 0.095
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
    r_in, r_out = 0.078, tw_rad
    r_mid = 0.5 * (r_in + r_out)
    r_tube = 0.5 * (r_out - r_in)
    prof = [
        (0.046, r_in), (0.050, r_mid - 0.5 * r_tube), (0.040, r_mid + 0.45 * r_tube),
        (0.022, r_out - 0.004), (0.000, r_out), (-0.022, r_out - 0.004),
        (-0.040, r_mid + 0.45 * r_tube), (-0.050, r_mid - 0.5 * r_tube), (-0.046, r_in),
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
        cylinder("TailHub", tail_wheel_center, 0.074, 0.094, exterior, mats["metal_hub"], axis=(1.0, 0.0, 0.0), vertices=24),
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
        print(f"[tempest-v] baked {out_npy} ({arr.shape})")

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

    # 1. Extract verified CC BY 4.0 manilov.ap Tempest shapes (including kab_G_G01 canopy)
    shapes = _parse_vrml_shapes(str(zip_path))
    _sync_canopy_profile_from_vrml(shapes)

    # 2. Rebuild cleanly into Iron Skies collections & contract nodes
    reset_scene()
    exterior = new_collection("EXTERIOR")
    cockpit = new_collection("COCKPIT")
    mats = create_materials(str(texture_dir))

    # --- Fuselage (`FuselageFront`, `FuselageCenter`, `FuselageRear`) ---
    _f_front, _f_center, f_rear = build_and_slice_fuselage(shapes["fuz_L_L02"][0], mats, exterior)

    # --- Wings + Split Hinged Flaps & Ailerons + Recessed Wheel Wells ---
    wl_v, wl_f = _heal_vrml_wing_cavity(shapes["Line_TT10"][0]["verts"], shapes["Line_TT10"][0]["faces"])
    wr_v, wr_f = _heal_vrml_wing_cavity(shapes["Line_TT11"][0]["verts"], shapes["Line_TT11"][0]["faces"])
    wing_l = build_mesh_obj(
        "WingL", wl_v, wl_f,
        exterior, mats["airframe"], subsurf_levels=1, crease_angle_deg=34.0, decimate_ratio=0.48, split_angle_deg=180.0,
    )
    wing_r = build_mesh_obj(
        "WingR", wr_v, wr_f,
        exterior, mats["airframe"], subsurf_levels=1, crease_angle_deg=34.0, decimate_ratio=0.48, split_angle_deg=180.0,
    )

    # Flap hinge planes: the trailing edge sweeps forward outboard, so the left hinge
    # normal is (+k, 1, 0) and the right (-k, 1, 0) (the sign was mirrored: wedge flaps).
    flap_l = _bisect_split(
        wing_l, Vector((-2.10, 0.56, -0.68)), Vector((0.13, 1.0, 0.0)).normalized(),
        -3.60, -0.62, "FlapSurfL", exterior, mats["airframe"],
    )
    flap_r = _bisect_split(
        wing_r, Vector((2.10, 0.56, -0.68)), Vector((-0.13, 1.0, 0.0)).normalized(),
        0.62, 3.60, "FlapSurfR", exterior, mats["airframe"],
    )
    # Ailerons |x| 3.64..5.98 on a straight hinge, leading edge at 72 % of the local chord
    # at both ends. The old hinge plane had its sweep mirrored (left (-0.27, 1, 0)), so it
    # ran from near the root leading edge to the tip trailing edge: a 1.18 m-chord wedge
    # at the root tapering to 6 cm at the tip.
    ail_fit = {}
    for sfx, wing, side in (("L", wing_l, -1.0), ("R", wing_r, 1.0)):
        y_root, y_tip = chord_fraction_hinge([wing], side, 3.64, 5.98, 0.72, y_probe=1.30)
        res = rebuild_trailing_surface(
            f"AileronSurf{sfx}", side, 3.64, 5.98, y_root, y_tip, [wing], [wing],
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

    well_hw = carve_and_build_wheel_wells([wing_l, wing_r], mats, exterior)

    for sfx, fl_obj in (("L", flap_l), ("R", flap_r)):
        set_part_tag(fl_obj, 5)
        piv = fit_leading_edge_pivot(fl_obj)
        fl_empty = empty(f"Flap{sfx}", piv, exterior)
        repivot_and_parent(fl_obj, piv, fl_empty)

    for sfx, ail_obj, side in (("L", ail_l, -1.0), ("R", ail_r, 1.0)):
        set_part_tag(ail_obj, 2)
        # Flush aileron trim tab sampled directly at the trailing edge
        # Trim tab laid along the aileron trailing edge (|x| 3.85..4.25); the old fixed
        # side * -14 deg yaw was mirrored and stood the tab out across the edge.
        tab_ctr, tab_yaw = trim_tab_pose(ail_obj, side, 3.85, 4.25)
        trim = box(f"AileronTrim_{sfx}", tuple(tab_ctr), (0.40, 0.06, 0.007), exterior, mats["airframe"], rotation=(0.0, side * math.radians(-5.2), tab_yaw))
        set_part_tag(trim, 2)
        ail_joined = join_meshes(f"AileronMesh_{sfx}", [ail_obj, trim], exterior)
        piv = ail_fit[sfx].pivot.copy()  # on the straight hinge axis (runtime pivot 0)
        ail_empty = empty(f"Aileron{sfx}", piv, exterior)
        repivot_and_parent(ail_joined, piv, ail_empty)

    # --- Tailplanes & Elevators (`Cylinder132`, `Cylinder151`) ---
    # Spec 0140 (JN802, CH 14095 & CC0 Tempest 3-view): raise donor tailplane & elevators +8.0 cm
    # (elevator hinge z = +0.155 -> +0.235 vs measured +0.240; root stays embedded in FuselageRear & Fin).
    tailplane_dz = 0.080
    tp_l = build_mesh_obj(
        "TailplaneL",
        [Vector((v.x, v.y, v.z + tailplane_dz)) for v in shapes["Cylinder132"][0]["verts"]],
        shapes["Cylinder132"][0]["faces"],
        exterior, mats["airframe"], subsurf_levels=1, crease_angle_deg=34.0, decimate_ratio=0.48, split_angle_deg=180.0,
    )
    tp_r = build_mesh_obj(
        "TailplaneR",
        [Vector((v.x, v.y, v.z + tailplane_dz)) for v in shapes["Cylinder151"][0]["verts"]],
        shapes["Cylinder151"][0]["faces"],
        exterior, mats["airframe"], subsurf_levels=1, crease_angle_deg=34.0, decimate_ratio=0.48, split_angle_deg=180.0,
    )
    elev_l = _bisect_split(
        tp_l, Vector((-1.0, -4.44, 0.16 + tailplane_dz)), Vector((-0.08, 1.0, 0.0)).normalized(),
        -2.15, -0.10, "ElevatorSurfL", exterior, mats["airframe"],
    )
    elev_r = _bisect_split(
        tp_r, Vector((1.0, -4.44, 0.16 + tailplane_dz)), Vector((0.08, 1.0, 0.0)).normalized(),
        0.10, 2.15, "ElevatorSurfR", exterior, mats["airframe"],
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
        te_pts = [v.co for v in el_obj.data.vertices if 0.50 <= abs(v.co.x) <= 0.86]
        te_y = min((p.y for p in te_pts), default=-4.89) + 0.025
        te_z = sum(p.z for p in te_pts if p.y <= te_y + 0.01) / max(1, sum(1 for p in te_pts if p.y <= te_y + 0.01)) if te_pts else 0.14 + tailplane_dz
        etrim = box(f"ElevatorTrim_{sfx}", (side * 0.68, te_y, te_z), (0.34, 0.055, 0.007), exterior, mats["airframe"])
        set_part_tag(etrim, 2)
        el_joined = join_meshes(f"ElevatorMesh_{sfx}", [el_obj, etrim], exterior)
        piv = fit_leading_edge_pivot(el_joined)
        el_empty = empty(f"Elevator{sfx}", piv, exterior)
        repivot_and_parent(el_joined, piv, el_empty)

    # --- Fin, Dorsal Fillet & Horn-Balanced Rudder (`Cylinder111`) ---
    fin_obj = build_mesh_obj(
        "Fin", shapes["Cylinder111"][0]["verts"], shapes["Cylinder111"][0]["faces"],
        exterior, mats["airframe"], subsurf_levels=1, crease_angle_deg=35.0, decimate_ratio=0.48, split_angle_deg=180.0,
    )
    # Bisect rudder below horn (Z <= 1.44, Y < -5.04) and horn balance (Z > 1.44, Y < -4.76)
    rud_lower = _bisect_split(
        fin_obj, Vector((0.0, -5.04, 0.50)), Vector((0.0, 1.0, 0.0)),
        -0.5, 0.5, "RudderLower", exterior, mats["airframe"], z_min=-1.0, z_max=1.44,
    )
    rud_horn = _bisect_split(
        fin_obj, Vector((0.0, -4.76, 1.60)), Vector((0.0, 1.0, 0.0)),
        -0.5, 0.5, "RudderHorn", exterior, mats["airframe"], z_min=1.44, z_max=2.5,
    )
    bpy.ops.object.select_all(action="DESELECT")
    fin_obj.select_set(True)
    bpy.context.view_layer.objects.active = fin_obj
    es_fin = fin_obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    es_fin.use_edge_angle = True
    es_fin.split_angle = math.radians(35.0)
    bpy.ops.object.modifier_apply(modifier=es_fin.name)
    set_part_tag(fin_obj, 7)

    rud_trim = box("RudderTrimTab", (0.0, -5.56, 0.45), (0.020, 0.12, 0.36), exterior, mats["airframe"])
    set_part_tag(rud_lower, 2)
    set_part_tag(rud_horn, 2)
    set_part_tag(rud_trim, 2)
    rud_pivot = Vector((0.0, -5.04, 0.85))
    rud_empty = empty("Rudder", rud_pivot, exterior)
    rud_body = join_meshes("RudderSurface", [rud_lower, rud_horn, rud_trim], exterior)
    repivot_and_parent(rud_body, rud_pivot, rud_empty)
    tail_nav = cylinder("NavLightTail", (0.0, -5.65, 0.16), 0.018, 0.032, exterior, mats["tail_lens"], axis=(0.0, 1.0, 0.0), vertices=10)
    repivot_and_parent(tail_nav, rud_pivot, rud_empty)

    # --- Chin Radiator, 12x Exhausts, 4x 20mm Hispano Cannon & Breech Blisters ---
    cowl_af, cowl_hw = build_chin_radiator_and_sabre_details(shapes, mats, exterior)

    # --- Bulbous Spinner & 4-Blade Propeller ---
    spinner_obj, _, sp_hw = build_propeller_and_spinner(shapes, mats, exterior)

    # --- Fine Exterior Hardware (Pitot, Dorsal/Ventral Aerials, Nav Lights, Fuel Caps) ---
    extra_hw: list[bpy.types.Object] = []
    # Port outer-wing Pitot tube (`Line30`)
    if "Line30" in shapes:
        for i, sh in enumerate(shapes["Line30"]):
            extra_hw.append(build_mesh_obj(f"Pitot_{i}", sh["verts"], sh["faces"], exterior, mats["chrome"], split_angle_deg=40.0))
    # Dorsal whip mast (`Line01`) + wire to fin tip
    if "Line01" in shapes:
        for i, sh in enumerate(shapes["Line01"]):
            extra_hw.append(build_mesh_obj(f"AntennaMast_{i}", sh["verts"], sh["faces"], exterior, mats["dark"], split_angle_deg=40.0))
    extra_hw.append(cylinder_between("AerialWire", (0.0, -1.65, 1.24), (0.0, -4.34, 1.78), 0.003, exterior, mats["dark"], vertices=6))
    # Ventral IFF whip (`Line34`)
    if "Line34" in shapes:
        for i, sh in enumerate(shapes["Line34"]):
            extra_hw.append(build_mesh_obj(f"IFFWhip_{i}", sh["verts"], sh["faces"], exterior, mats["dark"], split_angle_deg=40.0))
    # Wingtip navigation lights
    extra_hw.append(cylinder("NavLightL", (-6.22, 1.75, -0.39), 0.022, 0.045, exterior, mats["port_lens"], axis=(0.0, 1.0, 0.0), vertices=10))
    extra_hw.append(cylinder("NavLightR", (6.22, 1.75, -0.39), 0.022, 0.045, exterior, mats["starboard_lens"], axis=(0.0, 1.0, 0.0), vertices=10))
    # Spine fuel filler cap
    extra_hw.append(cylinder("FuelCap", (0.0, 1.45, 0.64), 0.055, 0.012, exterior, mats["metal_hub"], axis=(0.0, 0.0, 1.0), vertices=16))

    # --- Consolidate Static Airframe & Hardware ---
    static_af = [wing_l, wing_r, tp_l, tp_r, fin_obj, spinner_obj] + cowl_af
    join_meshes("ExteriorStatic", static_af, exterior)
    join_meshes("ExteriorHardware", well_hw + cowl_hw + sp_hw + extra_hw, exterior)

    # --- Canopy (`Canopy` + `CanopyHood`), Exterior Tub (`CanopyFrameLegacy`), & Fallback Cockpit ---
    build_tempest_canopy(mats, exterior)
    build_exterior_cockpit_legacy(mats, exterior)
    build_fallback_cockpit(cockpit, mats)

    # --- Articulated Wide-Track Landing Gear ---
    build_landing_gear(shapes, f_rear, mats, exterior)

    # --- Contract Empties ---
    empty("DamageSmokeAnchor", (0.0, 2.80, 0.05), exterior)

    # 3. Single 4K non-overlapping UV atlas for all `airframe` meshes + UVs for hardware
    painted = textured_objects(collection_objects(exterior), "airframe")
    atlas_unwrap(painted, margin=0.0045)
    others = [
        obj for obj in collection_objects(exterior) + collection_objects(cockpit)
        if obj.type == "MESH" and obj not in painted
    ]
    uv_unwrap_all(others)

    # 4. Bake 2K Cycles AO + 4K world geometry buffers, then synthesize 4K PBR maps
    ao_path = str(texture_dir / "tempest_v_camo_ao.png")
    if not fast:
        cache_dir = os.path.expanduser("~/.cache/iron-skies/agy-tempest/skin_bake")
        os.makedirs(cache_dir, exist_ok=True)
        bake_atlas_ao(painted, ao_path, size=2048)
        shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))
        bake_geometry_buffers(painted, cache_dir, size=4096)

        subprocess.run(
            [
                "python3",
                str(Path(__file__).resolve().parent / "build_tempest_skin.py"),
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

    # Clean up temporary bake color attribute
    for obj in collection_objects(exterior):
        if obj.type == "MESH" and (attr := obj.data.color_attributes.get("part_tag")):
            obj.data.color_attributes.remove(attr)

    # 5. Scene metadata, save .blend, and export LOD0 GLB
    scene = bpy.context.scene
    scene["aircraft_id"] = ID
    scene["display_name"] = "Hawker Tempest V"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG/eye"
    scene["model_variant"] = "Tempest V Series 2 (No. 3 Sqn JF-E JN751, CC BY 4.0 manilov.ap base)"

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
