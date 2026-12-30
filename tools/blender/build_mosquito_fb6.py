"""Build the photoreal de Havilland Mosquito FB Mk VI exterior from the CC BY 4.0 jpo1703 base mesh.

Reproducible pipeline:
  1. Imports the CC BY 4.0 Mosquito base mesh by `jpo1703`
     (`art/reference-models/mosquito-jpo1703/source/mos.zip` -> `mos.dae`),
     scales from decimetres to metres, shifts into the Iron Skies Blender frame
     (`+Y` nose, `+X` starboard, `+Z` up, origin at CoG), and strips all
     third-party textures, materials, empties, and raw cockpit placeholders.
  2. Welds split COLLADA vertices, sculpts the cockpit cutout to align strictly
     with the untouched `mosquito-fb6_cockpit.glb`, applies sharp-crease-
     preserving subdivision to smooth airframe curves while keeping trailing
     edges and radiator lips crisp, and separates every moving control surface
     (`FlapL`/`FlapR` with split inner/outer flaps, `AileronL`/`AileronR`,
     `ElevatorL`/`ElevatorR`, `Rudder`) with leading-edge hinge pivots.
  3. Upgrades to authentic mid-1944 **Mosquito FB Mk VI** detail:
     - Solid fighter-bomber nose with 4x .303 Browning upper nose muzzles and
       4x 20 mm Hispano Mk II belly cannon troughs, blast tubes & chutes
     - Swept wing-root Merlin 25 chin-radiator leading-edge intakes with
       vertical splitter vanes, recessed radiator cores & ventral exit flaps
     - Tall Merlin 25 nacelles fairing flush to the flap trailing edge with
       12x upper/lower shrouded exhaust manifolds (6 per nacelle bank)
     - Twin 3-blade de Havilland Hydromatic `PropellerL` & `PropellerR`
       (3.81 m diameter) and smooth painted spinners at exact `aircraft.json`
       engine centres
     - Carved nacelle wheel bays with RAF Interior Grey-Green liners, spar ribs,
       retract jacks, hydraulic lines & curved bay doors
     - Articulated aft-folding `GearMainL`/`GearMainR` (twin A-frame struts,
       X-braces, rubber mudguards, `GearOleoL`/`GearOleoR`, treaded
       `GearWheelL`/`GearWheelR`) and `GearTail` (`GearWheelTail`) at exact
       `aircraft.json` runway stance (`Z = -2.310` main, `-1.030` tail)
     - Framed flat armoured windscreen + blown side-blister canopy (`Canopy` +
       `CanopyHood`, aligned to `mosquito-fb6_cockpit.glb`) and detailed
       two-seat `CanopyFrameLegacy` exterior cockpit interior
     - Ventral bomb-bay seam doors, wingtip/tail nav lights, pitot tube,
       dorsal aerial mast + wires + DF loop.
  4. Packs all painted airframe surfaces into a single 4K UV atlas, bakes
     2K Cycles world-space AO and 4K world geometry buffers (`pos.npy`,
     `nrm.npy`, `tag.npy`), and synthesises 100% original 4K PBR maps
     (`mosquito_paint_albedo.png`, `mosquito_camo_normal.png`,
     `mosquito_camo_orm.png`, `mosquito_camo_ao.png`) via
     `build_mosquito_fb6_skin.py` (Protected ADR-0015).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_mosquito_fb6.py

Fast geometry-only test (skips 4K texture bakes):
    AIRCRAFT_FAST=1 flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_mosquito_fb6.py

Outputs:
    game/assets/aircraft/mosquito-fb6/model/mosquito-fb6_lod0.glb
    art/aircraft/mosquito-fb6/mosquito-fb6.blend
"""

from __future__ import annotations

import math
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))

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
from hinged_surface import chord_fraction_hinge, godot_axis, rebuild_trailing_surface  # noqa: E402
from aircraft_paint import (  # noqa: E402
    atlas_unwrap,
    bake_atlas_ao,
    textured_objects,
)

# ---------------------------------------------------------------------------
# Authoritative dimensions & frame constants
# ---------------------------------------------------------------------------

ID = "mosquito-fb6"
SPAN = 16.51
LENGTH = 12.34

# Compatibility export for build_mosquito_fb6_cockpit.py (preserved untouched).
COG_S = 3.40


def y(s: float) -> float:
    """Model Y of a station measured aft of the MAP 336 datum nose."""
    return COG_S - s


# jpo1703 mos.dae is in decimetres with +Y forward, +Z up. Scaling by 0.1 and
# shifting by (0, +0.34, -0.11) aligns the fuselage sill and cockpit cutout
# cleanly around untouched mosquito-fb6_cockpit.glb (Y in [-0.21, +2.06],
# Z in [-0.29, +1.00]) while keeping exact 16.51 m span and 12.34 m length.
SHIFT = Vector((0.0, 0.34, -0.11))

# Exact aircraft.json engine & propeller datum.
ENGINE_X = 2.4892
ENGINE_Z = -0.120
PROP_Y = 2.830
PROP_RADIUS = 1.905  # 3.81 m de Havilland Hydromatic 3-blade

# Exact aircraft.json static runway wheel contact stance:
#   Main: (0.73 fwd, +-2.4892, -2.310 contact) with R = 0.485 m -> centre Z = -1.825 m
#   Tail: (-7.73 aft, 0.0, -1.030 contact) with R = 0.215 m -> centre Z = -0.815 m
MAIN_WHEEL_POS = (ENGINE_X, 0.730, -1.825)
MAIN_WHEEL_RADIUS = 0.485
MAIN_WHEEL_WIDTH = 0.325
TAIL_WHEEL_POS = (0.0, -7.730, -0.815)
TAIL_WHEEL_RADIUS = 0.215
TAIL_WHEEL_WIDTH = 0.148

# Canopy datum shared with build_mosquito_fb6_cockpit.py (7-point arched Mosquito canopy,
# aligned to PD MAP 336 & CC0 RR299 side profile: windscreen foot s=1.28 / y=+2.12, top bow
# s=1.70 / y=+1.70, windscreen slope y=+1.91 at z=0.78, arched crown Z=0.992 / frame 1.006).
CANOPY_SECTIONS = (
    (1.28, [(-0.455, 0.495), (-0.335, 0.570), (-0.175, 0.570), (0.000, 0.570), (0.175, 0.570), (0.335, 0.570), (0.455, 0.495)]),
    (1.70, [(-0.535, 0.565), (-0.355, 0.952), (-0.185, 0.952), (0.000, 0.952), (0.185, 0.952), (0.355, 0.952), (0.535, 0.565)]),
    (2.12, [(-0.550, 0.585), (-0.355, 0.956), (-0.210, 0.986), (0.000, 0.992), (0.210, 0.986), (0.355, 0.956), (0.550, 0.585)]),
    (2.86, [(-0.555, 0.640), (-0.340, 0.885), (-0.210, 0.908), (0.000, 0.914), (0.210, 0.908), (0.340, 0.885), (0.555, 0.640)]),
    (3.24, [(-0.508, 0.650), (-0.275, 0.790), (-0.145, 0.816), (0.000, 0.824), (0.145, 0.816), (0.275, 0.790), (0.508, 0.650)]),
    (3.61, [(-0.255, 0.730), (-0.155, 0.764), (-0.080, 0.778), (0.000, 0.784), (0.080, 0.778), (0.155, 0.764), (0.255, 0.730)]),
)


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


def make_bvh(objs: list[bpy.types.Object]) -> BVHTree:
    verts: list[Vector] = []
    tris: list[tuple[int, int, int]] = []
    for obj in objs:
        obj.data.calc_loop_triangles()
        off = len(verts)
        verts.extend(obj.matrix_world @ v.co for v in obj.data.vertices)
        tris.extend((t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off) for t in obj.data.loop_triangles)
    return BVHTree.FromPolygons(verts, tris, all_triangles=True)


def set_part_tag(obj: bpy.types.Object, tag_id: int) -> None:
    """Tag every loop corner with ``part_tag`` (R = tag_id/10, G = 1) for skin synthesis."""
    attr = obj.data.color_attributes.get("part_tag")
    if attr is None:
        attr = obj.data.color_attributes.new(name="part_tag", type="FLOAT_COLOR", domain="CORNER")
    val = tag_id / 10.0
    n = len(attr.data)
    attr.data.foreach_set("color", [val, 1.0, 0.0, 1.0] * n)


def build_mesh_obj(
    name: str,
    verts: list[Vector] | list[tuple[float, float, float]],
    faces: list[tuple[int, ...]],
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
    pivot: Vector | None = None,
    subsurf_levels: int = 0,
    crease_angle_deg: float = 34.0,
    decimate_ratio: float | None = None,
    split_angle_deg: float = 38.0,
    recalc_normals: bool = True,
    smooth: bool = True,
) -> bpy.types.Object:
    """Construct a Blender mesh object with optional crease-preserving subdivision."""
    mesh = bpy.data.meshes.new(name)
    if pivot is not None:
        verts_local = [Vector(v) - pivot for v in verts]
    else:
        verts_local = [Vector(v) for v in verts]
    mesh.from_pydata(verts_local, [], faces)

    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0003)
    if recalc_normals:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if subsurf_levels > 0:
        crease_layer = bm.edges.layers.float.new("crease_edge")
        thresh = math.radians(crease_angle_deg)
        for e in bm.edges:
            if not e.is_manifold or e.calc_face_angle(0.0) > thresh:
                e[crease_layer] = 0.92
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
        for poly in obj.data.polygons:
            poly.use_smooth = True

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


# ---------------------------------------------------------------------------
# Import & extract verified CC BY 4.0 jpo1703 Mosquito base mesh
# ---------------------------------------------------------------------------


def _extract_welded_islands(obj: bpy.types.Object) -> list[dict]:
    mw = obj.matrix_world
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    for v in bm.verts:
        v.co = (mw @ v.co) * 0.1 + SHIFT
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0005)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    visited = set()
    islands = []
    for f in bm.faces:
        if f.index in visited:
            continue
        stack = [f]
        visited.add(f.index)
        faces_list = []
        verts_set = set()
        while stack:
            cur = stack.pop()
            faces_list.append(cur)
            for v in cur.verts:
                verts_set.add(v)
                for lf in v.link_faces:
                    if lf.index not in visited:
                        visited.add(lf.index)
                        stack.append(lf)
        vlist = list(verts_set)
        vmap = {v.index: i for i, v in enumerate(vlist)}
        pts = [v.co.copy() for v in vlist]
        face_idx = [tuple(vmap[v.index] for v in fc.verts) for fc in faces_list]
        lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        islands.append({
            "verts": pts,
            "faces": face_idx,
            "n_faces": len(faces_list),
            "lo": lo,
            "hi": hi,
            "ctr": 0.5 * (lo + hi),
            "size": hi - lo,
        })
    bm.free()
    islands.sort(key=lambda d: d["n_faces"], reverse=True)
    return islands


def _import_collada_fallback(dae_path: str) -> None:
    """Pure-Python COLLADA 1.4 mesh loader fallback when Blender lacks wm.collada_import."""
    import xml.etree.ElementTree as ET
    import numpy as np

    root = ET.parse(dae_path).getroot()
    ns = {"c": root.tag.split("}")[0].strip("{")} if "}" in root.tag else {}
    p = "c:" if ns else ""

    unit_el = root.find(f".//{p}asset/{p}unit", ns)
    unit = float(unit_el.attrib.get("meter", "1.0")) if unit_el is not None else 1.0
    up_el = root.find(f".//{p}asset/{p}up_axis", ns)
    up_axis = (up_el.text or "Z_UP").strip() if up_el is not None else "Z_UP"

    geos = {g.attrib["id"]: g for g in root.findall(f".//{p}library_geometries/{p}geometry", ns)}

    def _node_local_mat(nd) -> Matrix:
        m = Matrix.Identity(4)
        for ch in nd:
            tag = ch.tag.split("}")[-1]
            if tag == "matrix" and ch.text:
                vals = [float(x) for x in ch.text.split()]
                m = m @ Matrix([vals[0:4], vals[4:8], vals[8:12], vals[12:16]])
            elif tag == "translate" and ch.text:
                tx, ty, tz = [float(x) for x in ch.text.split()]
                m = m @ Matrix.Translation((tx, ty, tz))
            elif tag == "rotate" and ch.text:
                rx, ry, rz, deg = [float(x) for x in ch.text.split()]
                if abs(deg) > 1e-9:
                    m = m @ Matrix.Rotation(math.radians(deg), 4, Vector((rx, ry, rz)))
            elif tag == "scale" and ch.text:
                sx, sy, sz = [float(x) for x in ch.text.split()]
                m = m @ Matrix.Diagonal((sx, sy, sz, 1.0))
        return m

    up_mat = (
        Matrix.Rotation(math.pi * 0.5, 4, "X")
        if up_axis == "Y_UP"
        else Matrix.Identity(4)
    ) @ Matrix.Diagonal((unit, unit, unit, 1.0))

    def _walk(nd, parent_mat: Matrix) -> None:
        wmat = parent_mat @ _node_local_mat(nd)
        ig = nd.find(f"{p}instance_geometry", ns)
        name = nd.attrib.get("name") or nd.attrib.get("id") or "ColladaNode"
        if ig is not None:
            gid = ig.attrib["url"].lstrip("#")
            g = geos.get(gid)
            if g is not None:
                m_el = g.find(f"{p}mesh", ns)
                sources = {s.attrib["id"]: s for s in m_el.findall(f"{p}source", ns)}
                verts_el = m_el.find(f"{p}vertices", ns)
                pos_src = verts_el.find(f'{p}input[@semantic="POSITION"]', ns).attrib["source"].lstrip("#")
                fa = sources[pos_src].find(f"{p}float_array", ns).text
                pts = np.fromstring(fa, sep=" ").reshape(-1, 3)
                verts = [(float(x), float(y_), float(z_)) for x, y_, z_ in pts]
                faces: list[tuple[int, ...]] = []
                for prim_tag in ("polylist", "triangles"):
                    for pl in m_el.findall(f"{p}{prim_tag}", ns):
                        inputs = pl.findall(f"{p}input", ns)
                        stride = max(int(i.attrib.get("offset", "0")) for i in inputs) + 1
                        v_off = next(
                            int(i.attrib.get("offset", "0"))
                            for i in inputs
                            if i.attrib.get("semantic") == "VERTEX"
                        )
                        p_idx = np.fromstring(pl.find(f"{p}p", ns).text, dtype=np.int64, sep=" ")
                        if prim_tag == "polylist":
                            vc = np.fromstring(pl.find(f"{p}vcount", ns).text, dtype=np.int64, sep=" ")
                        else:
                            vc = np.full(int(pl.attrib.get("count", len(p_idx) // (3 * stride))), 3, dtype=np.int64)
                        pos = 0
                        for n in vc:
                            n_i = int(n)
                            face = tuple(int(p_idx[(pos + k) * stride + v_off]) for k in range(n_i))
                            pos += n_i
                            if n_i >= 3 and len(set(face)) == n_i:
                                faces.append(face)
                me = bpy.data.meshes.new(name)
                me.from_pydata(verts, [], faces)
                me.update()
                obj = bpy.data.objects.new(name, me)
                bpy.context.scene.collection.objects.link(obj)
                obj.matrix_world = up_mat @ wmat
        for ch in nd.findall(f"{p}node", ns):
            _walk(ch, wmat)

    for vs in root.findall(f".//{p}library_visual_scenes/{p}visual_scene", ns):
        for nd in vs.findall(f"{p}node", ns):
            _walk(nd, Matrix.Identity(4))


def extract_jpo_assets(zip_path: str) -> dict[str, object]:
    """Unzip mos.dae into temp space, import, strip third-party materials/images, and classify islands."""
    reset_scene()
    with tempfile.TemporaryDirectory() as tmpdir:
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extract("mos.dae", tmpdir)
        dae_path = os.path.join(tmpdir, "mos.dae")
        try:
            bpy.ops.wm.collada_import(filepath=dae_path)
        except AttributeError:
            _import_collada_fallback(dae_path)

    body_isls = _extract_welded_islands(bpy.data.objects["body"])
    mech_isls = _extract_welded_islands(bpy.data.objects["mech.1"])

    groups: dict[str, object] = {
        "main_hull": None,
        "nacelle_l": None,
        "nacelle_r": None,
        "outer_wing_l": None,
        "outer_wing_r": None,
        "rudder": None,
        "elevator_l": None,
        "elevator_r": None,
        "bay_doors": [],
        "exhaust_shrouds": [],
        "nacelle_scoops": [],
        "oil_coolers": [],
        "rad_vanes": [],
        "rad_grilles": [],
        "aileron_horns": [],
        "tailplane_horns": [],
        "rudder_hinges": [],
        "fin_mast": None,
        "mudguards": [],
    }

    for isl in body_isls:
        nf = isl["n_faces"]
        lo, hi, ctr, sz = isl["lo"], isl["hi"], isl["ctr"], isl["size"]
        if nf > 2500 and sz.y > 10.0:
            groups["main_hull"] = isl
        elif 800 < nf < 1400 and sz.y > 3.5 and ctr.x < -1.5:
            groups["nacelle_l"] = isl
        elif 800 < nf < 1400 and sz.y > 3.5 and ctr.x > 1.5:
            groups["nacelle_r"] = isl
        elif 280 < nf < 450 and sz.x > 4.0 and ctr.x < -3.0:
            groups["outer_wing_l"] = isl
        elif 280 < nf < 450 and sz.x > 4.0 and ctr.x > 3.0:
            groups["outer_wing_r"] = isl
        elif 280 < nf < 400 and abs(ctr.x) < 0.05 and hi.z > 2.2:
            groups["rudder"] = isl
        elif 200 < nf < 280 and ctr.y < -7.5 and ctr.x < -0.5:
            groups["elevator_l"] = isl
        elif 200 < nf < 280 and ctr.y < -7.5 and ctr.x > 0.5:
            groups["elevator_r"] = isl
        elif nf == 94 and sz.y > 1.5:
            groups["bay_doors"].append(isl)
        elif nf == 60 and 1.5 < ctr.y < 2.6 and 1.8 < abs(ctr.x) < 3.1:
            groups["exhaust_shrouds"].append(isl)
        elif nf == 46 and 1.1 < ctr.y < 1.8 and abs(ctr.x) > 2.7:
            groups["nacelle_scoops"].append(isl)
        elif nf == 42 and abs(ctr.x) < 0.05 and hi.z > 1.8:
            groups["fin_mast"] = isl
        elif nf == 40 and 2.2 < ctr.y < 2.6 and 2.3 < abs(ctr.x) < 2.8 and ctr.z < -0.35:
            groups["oil_coolers"].append(isl)
        elif nf == 40 and ctr.y < -7.4:
            groups["rudder_hinges"].append(isl)
        elif nf == 20 and 1.0 < ctr.y < 1.5 and 0.6 < abs(ctr.x) < 1.9:
            groups["rad_vanes"].append(isl)
        elif nf == 12 and 1.8 < ctr.y < 2.0 and 2.2 < abs(ctr.x) < 2.8 and ctr.z < -0.6:
            groups["rad_grilles"].append(isl)
        elif nf == 11 and abs(ctr.x) > 4.5:
            groups["aileron_horns"].append(isl)
        elif nf in (15, 16) and ctr.y < -7.5:
            groups["tailplane_horns"].append(isl)

    for isl in mech_isls:
        nf = isl["n_faces"]
        lo, hi, ctr, sz = isl["lo"], isl["hi"], isl["ctr"], isl["size"]
        if 70 <= nf <= 110 and 1.8 < abs(ctr.x) < 2.9 and -0.4 < ctr.y < 1.2 and -1.8 < ctr.z < -0.8:
            groups["mudguards"].append(isl)

    assert groups["main_hull"] and groups["nacelle_l"] and groups["nacelle_r"], "Missing core hull/nacelles"
    assert groups["outer_wing_l"] and groups["outer_wing_r"], "Missing outer wings"
    assert groups["rudder"] and groups["elevator_l"] and groups["elevator_r"], "Missing tail surfaces"
    return groups


# ---------------------------------------------------------------------------
# Cockpit opening sculpting & control-surface bisect separation
# ---------------------------------------------------------------------------


def sculpt_cockpit_opening(hull_obj: bpy.types.Object) -> None:
    """Cleanly open the cockpit interior floor/deck without tearing the outer sill."""
    bm = bmesh.new()
    bm.from_mesh(hull_obj.data)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    # Delete only interior faces strictly inside the cockpit tub volume so
    # CabinShadowTub and CanopyFrameLegacy sit cleanly inside without outer-sill tears.
    del_faces = []
    for f in bm.faces:
        c = f.calc_center_median()
        if abs(c.x) < 0.44 and 0.35 <= c.y <= 1.85 and c.z > 0.25:
            del_faces.append(f)
    if del_faces:
        bmesh.ops.delete(bm, geom=del_faces, context="FACES")

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(hull_obj.data)
    bm.free()
    hull_obj.data.update()


def align_nacelle_front_to_engine(nac_obj: bpy.types.Object, sign: float) -> None:
    """Smoothly blend the forward nacelle cowling ring (Y > 1.85) onto exact aircraft.json
    engine axis (sign * ENGINE_X, ENGINE_Z) so the spinner mates with zero gap or step."""
    # JPO starboard nacelle front ring center is (2.4656, 2.592, -0.0872), R ~ 0.416.
    dx_target = sign * (ENGINE_X - 2.4656)
    dz_target = ENGINE_Z - (-0.0872)
    for v in nac_obj.data.vertices:
        if v.co.y > 1.85:
            t = min(1.0, (v.co.y - 1.85) / (2.59 - 1.85))
            s = t * t * (3.0 - 2.0 * t)
            v.co.x += dx_target * s
            v.co.z += dz_target * s
    nac_obj.data.update()


def trim_nacelle_aft_lower(nac_obj: bpy.types.Object) -> None:
    """Remove the abrupt pinched lower-aft stub of raw jpo1703 NacelleL/R behind Y=-0.92
    (below Z=-0.04, aligned exactly to gear.toml's [[loft]] 'lower nacelle' aft boundary)
    so the full-length parametric NacelleTailCone replaces it seamlessly with zero notch."""
    bm = bmesh.new()
    bm.from_mesh(nac_obj.data)
    bm.faces.ensure_lookup_table()
    # Bisect lower nacelle faces cleanly at Y = -0.92 (exact gear.toml loft boundary)
    low_faces = [
        f for f in bm.faces
        if any(v.co.y < -0.72 and v.co.z < -0.02 for v in f.verts)
    ]
    if low_faces:
        geom = list({v for f in low_faces for v in f.verts}) + list({e for f in low_faces for e in f.edges}) + low_faces
        bmesh.ops.bisect_plane(
            bm, geom=geom,
            plane_co=(0.0, -0.92, 0.0), plane_no=(0.0, 1.0, 0.0),
            clear_inner=False, clear_outer=False,
        )
    drop = [
        f for f in bm.faces
        if f.calc_center_median().y < -0.922 and f.calc_center_median().z < -0.04
    ]
    if drop:
        bmesh.ops.delete(bm, geom=drop, context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(nac_obj.data)
    bm.free()
    nac_obj.data.update()


def build_wing_root_radiators(
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[list[bpy.types.Object], list[bpy.types.Object]]:
    """Build swept Merlin 25 wing-root leading-edge radiator housings (|X| in [0.58, 2.08],
    extending the inner wing leading edge forward to Y=+1.638 m per MAP 336 & real Mosquito
    FB Mk VI geometry) with recessed open rectangular intakes, dark matrix cores, horizontal
    splitter shelves, and vertical 3-bay divider vanes."""
    rad_af: list[bpy.types.Object] = []
    rad_hw: list[bpy.types.Object] = []

    def _wing_top_bot(ax: float) -> tuple[float, float, float, float, float, float]:
        """Return (z_top_aft, z_bot_aft, z_top_mid, z_bot_mid, z_lip_top, z_lip_bot) along inner wing dihedral."""
        t = max(-0.25, min(1.15, (ax - 0.85) / (1.95 - 0.85)))
        z_t_aft = 0.206 + 0.042 * t    # smooth tangent into inner wing upper skin at y=0.68
        z_b_aft = -0.285 + 0.098 * t   # smooth tangent into inner wing lower skin at y=0.68
        z_t_mid = 0.170 + 0.044 * t    # gentle monotonic camber at y=1.18
        z_b_mid = -0.246 + 0.092 * t   # gentle monotonic camber at y=1.18
        z_l_top = 0.122 + 0.044 * t    # crisp upper intake lip at y=1.638
        z_l_bot = -0.200 + 0.088 * t   # crisp lower intake lip at y=1.602
        return z_t_aft, z_b_aft, z_t_mid, z_b_mid, z_l_top, z_l_bot

    for side, sfx in ((-1.0, "L"), (1.0, "R")):
        xs_mouth = [0.72, 0.84, 1.02, 1.22, 1.42, 1.62, 1.80, 1.92]

        def _outer_profile(ax: float, recessed: bool, y_back_inset: float = 0.0) -> list[tuple[float, float, float]]:
            zt0, zb0, ztm, zbm, zlt, zlb = _wing_top_bot(ax)
            x = side * ax
            y_lip_t = 1.638 - y_back_inset
            y_lip_b = 1.602 - y_back_inset
            lip_r = 0.014
            # Smooth monotonic upper exterior contour (aft -> forward lip, no slope kink at y=0.90)
            pts = [
                (x, 0.68, zt0 - 0.004),
                (x, 0.92, 0.55 * zt0 + 0.45 * ztm + 0.004),
                (x, 1.18, ztm),
                (x, 1.42, 0.42 * ztm + 0.58 * zlt + 0.004),
                (x, y_lip_t - 0.078, zlt + 0.008),
                (x, y_lip_t - 0.012, zlt + 0.005),
                (x, y_lip_t, zlt - 0.004),
                (x, y_lip_t - 0.010, zlt - lip_r),
            ]
            if recessed:
                pts.extend([
                    (x, 1.56, zlt - lip_r - 0.004),
                    (x, 1.445, zlt - lip_r - 0.010),
                    (x, 1.445, zlb + lip_r + 0.010),
                    (x, 1.54, zlb + lip_r + 0.004),
                ])
            else:
                zm = 0.5 * (zlt + zlb)
                ym = 0.5 * (y_lip_t + y_lip_b) + 0.004
                pts.extend([
                    (x, ym, zm + 0.35 * (zlt - zlb)),
                    (x, ym, zm),
                    (x, ym, zm - 0.35 * (zlt - zlb)),
                ])
            # Smooth monotonic lower lip & exterior belly contour (forward lip -> aft)
            pts.extend([
                (x, y_lip_b - 0.010, zlb + lip_r),
                (x, y_lip_b, zlb + 0.004),
                (x, y_lip_b - 0.012, zlb - 0.005),
                (x, y_lip_b - 0.082, zlb - 0.010),
                (x, 1.38, 0.42 * zbm + 0.58 * zlb - 0.005),
                (x, 1.18, zbm),
                (x, 0.92, 0.55 * zb0 + 0.45 * zbm - 0.003),
                (x, 0.68, zb0 + 0.005),
            ])
            return pts

        mouth_rings = [_outer_profile(ax, recessed=True) for ax in xs_mouth]
        # Slightly sweep the fuselage-embedded inner cheek back by 2.5 cm so it tucks cleanly
        # into the curved fuselage cheek with zero protruding corner bevel.
        cheek_in_rings = [
            _outer_profile(0.56, recessed=False, y_back_inset=0.022),
            _outer_profile(0.65, recessed=False, y_back_inset=0.004),
            _outer_profile(0.724, recessed=False, y_back_inset=0.0),
        ]
        cheek_out_rings = [
            _outer_profile(1.916, recessed=False, y_back_inset=0.0),
            _outer_profile(1.99, recessed=False, y_back_inset=0.008),
            _outer_profile(2.08, recessed=False, y_back_inset=0.025),
        ]
        if side < 0.0:
            mouth_rings.reverse()
            cheek_in_rings.reverse()
            cheek_out_rings.reverse()

        cowl_parts = [
            loft(f"RadMouth_{sfx}", mouth_rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=40.0),
            loft(f"RadCheekIn_{sfx}", cheek_in_rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=40.0),
            loft(f"RadCheekOut_{sfx}", cheek_out_rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=40.0),
        ]
        # Keep ExteriorSkin strictly single-material (`airframe`); recessed inner duct walls
        # are darkened in build_mosquito_fb6_skin.py + Cycles AO bake, and backed by dark hardware liners.
        cowl_joined = join_meshes(f"WingRootRadiator_{sfx}", cowl_parts, exterior)
        set_part_tag(cowl_joined, 0)
        rad_af.append(cowl_joined)

        # 2. Dark recessed radiator matrix core + horizontal splitter shelf + 4 vertical bay vanes
        _, _, _, _, zlt_in, zlb_in = _wing_top_bot(0.74)
        _, _, _, _, zlt_out, zlb_out = _wing_top_bot(1.90)
        z_mid_c = 0.25 * (zlt_in + zlb_in + zlt_out + zlb_out)
        dihedral_rad = math.atan2(0.5 * (zlt_out + zlb_out) - 0.5 * (zlt_in + zlb_in), 1.90 - 0.74)

        rad_hw.append(box(
            f"RadiatorCore_{sfx}",
            (side * 1.32, 1.452, z_mid_c),
            (1.20, 0.040, 0.295),
            exterior, mats["exhaust_bore"],
            rotation=(0.0, -side * dihedral_rad, 0.0),
        ))
        for k in range(11):
            ax = 0.78 + k * (1.86 - 0.78) / 10.0
            _, _, _, _, zlt, zlb = _wing_top_bot(ax)
            rad_hw.append(box(
                f"RadiatorFin_{sfx}_{k}",
                (side * ax, 1.474, 0.5 * (zlt + zlb)),
                (0.008, 0.012, max(0.16, (zlt - zlb) - 0.042)),
                exterior, mats["dark"],
            ))
        rad_hw.append(box(
            f"RadiatorShelf_{sfx}",
            (side * 1.32, 1.530, z_mid_c),
            (1.20, 0.145, 0.014),
            exterior, mats["metal_strut"],
            rotation=(0.0, -side * dihedral_rad, 0.0),
        ))
        for v_idx, ax in enumerate((0.96, 1.24, 1.52, 1.74)):
            _, _, _, _, zlt, zlb = _wing_top_bot(ax)
            h_vane = max(0.18, (zlt - zlb) - 0.036)
            rad_hw.append(box(
                f"RadiatorVane_{sfx}_{v_idx}",
                (side * ax, 1.535, 0.5 * (zlt + zlb)),
                (0.016, 0.155, h_vane),
                exterior, mats["metal_strut"],
            ))

    return rad_af, rad_hw


def build_nacelle_tail_cone(
    side: float,
    sfx: str,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> bpy.types.Object:
    """Build full-profile streamlined Mosquito nacelle tail cone (Y in [-0.84, -2.338])
    matching the exact lower nacelle U-section continuously across gear.toml's [[loft]]
    seam at Y=-0.92 and tapering past the wing trailing edge (Y=-1.91) to a rounded
    hemispherical tail cone at Y=-2.338 m per MAP 336 & Mosquito FB Mk VI photos."""
    cx = side * ENGINE_X
    # Stations ordered aft -> forward (increasing Y) so CCW XZ rings face natively outward!
    # Tuple: (y, hw_in, hw_out, z_mid, z_top, z_bot, lower_superellipse_n)
    # Forward stations Y=-0.84..-0.92 match raw NacelleR's exact flank width right up into
    # the wing underside (z_mid=-0.12 -> z_top=+0.06) so there is zero vertical shelf/groove
    # above gear.toml's [[loft]] angle=-10° boundary at Y=-0.92.
    stations = [
        (-2.338, 0.008, 0.008,  0.020,  0.024,  0.014, 2.00),
        (-2.320, 0.032, 0.032,  0.014,  0.028,  0.004, 2.00),
        (-2.280, 0.064, 0.062, -0.004,  0.032, -0.028, 2.00),
        (-2.200, 0.118, 0.112, -0.032,  0.038, -0.104, 2.00),
        (-2.100, 0.174, 0.166, -0.060,  0.044, -0.204, 2.05),
        (-2.000, 0.222, 0.214, -0.084,  0.048, -0.308, 2.15),
        (-1.880, 0.266, 0.258, -0.104,  0.052, -0.430, 2.30),
        (-1.720, 0.284, 0.264, -0.116,  0.056, -0.585, 2.50),
        (-1.550, 0.296, 0.268, -0.122,  0.058, -0.722, 2.75),
        (-1.360, 0.308, 0.272, -0.124,  0.060, -0.832, 3.00),
        (-1.180, 0.320, 0.275, -0.124,  0.060, -0.888, 3.20),
        (-1.000, 0.334, 0.278, -0.122,  0.060, -0.906, 3.30),
        (-0.920, 0.346, 0.282, -0.120,  0.060, -0.908, 3.35),
        (-0.840, 0.365, 0.288, -0.120,  0.060, -0.908, 3.35),
    ]
    n_seg = 24
    rings = []
    for sy, hw_in, hw_out, z_mid, z_top, z_bot, n_pow in stations:
        rz_top = max(0.003, z_top - z_mid)
        rz_bot = max(0.003, z_mid - z_bot)
        exp = 2.0 / n_pow
        ring = []
        for j in range(n_seg):
            ang = math.tau * j / n_seg
            ca, sa = math.cos(ang), math.sin(ang)
            is_out = (ca * side) >= 0.0
            rx = hw_out if is_out else hw_in
            if sa >= 0.0:
                dx = rx * ca
                dz = rz_top * sa
            else:
                dx = rx * math.copysign(abs(ca) ** exp, ca)
                dz = -rz_bot * (abs(sa) ** exp)
            ring.append((cx + dx, sy, z_mid + dz))
        rings.append(ring)

    obj = loft(
        f"NacelleTailCone_{sfx}", rings, exterior, mats["airframe"],
        cap_start=True, cap_end=True, split_angle_deg=42.0,
    )
    set_part_tag(obj, 1)
    return obj


def _bisect_split_mesh(
    src_obj: bpy.types.Object,
    plane_co: Vector,
    plane_no: Vector,
    x_min: float,
    x_max: float,
    aft_name: str,
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
    y_min: float = -math.inf,
) -> bpy.types.Object:
    """Bisect *src_obj* inside [x_min, x_max] along plane (plane_co, plane_no),
    keeping the forward portion on *src_obj* and spawning the aft control surface.
    Nothing behind *y_min* is touched: the hull also holds the tailplane."""
    # Pre-split the full mesh at x_min and x_max along the wing span, or use a clean
    # face-mask bisect so only the spanwise bay [x_min, x_max] is cut.
    bm_fwd = bmesh.new()
    bm_fwd.from_mesh(src_obj.data)
    bm_fwd.faces.ensure_lookup_table()

    # Sub-select faces overlapping [x_min - 0.05, x_max + 0.05] and aft of hinge - 0.35
    cut_geom_fwd = []
    for f in bm_fwd.faces:
        xs = [v.co.x for v in f.verts]
        if max(xs) >= x_min - 0.02 and min(xs) <= x_max + 0.02 and f.calc_center_median().y > y_min:
            # Check if near or aft of plane
            if any((v.co - plane_co).dot(plane_no) < 0.35 for v in f.verts):
                cut_geom_fwd.append(f)
    if cut_geom_fwd:
        edges = {e for f in cut_geom_fwd for e in f.edges}
        verts = {v for f in cut_geom_fwd for v in f.verts}
        bmesh.ops.bisect_plane(
            bm_fwd,
            geom=list(verts) + list(edges) + cut_geom_fwd,
            plane_co=plane_co,
            plane_no=plane_no,
            clear_inner=False,
            clear_outer=False,
        )
        # Also bisect cleanly at x_min and x_max aft of the hinge plane
        for xb in (x_min, x_max):
            aft_faces = [
                f for f in bm_fwd.faces
                if (f.calc_center_median() - plane_co).dot(plane_no) < 0.02
                and f.calc_center_median().y > y_min
                and min(v.co.x for v in f.verts) <= xb <= max(v.co.x for v in f.verts)
            ]
            if aft_faces:
                es = {e for f in aft_faces for e in f.edges}
                vs = {v for f in aft_faces for v in f.verts}
                bmesh.ops.bisect_plane(
                    bm_fwd,
                    geom=list(vs) + list(es) + aft_faces,
                    plane_co=(xb, 0.0, 0.0),
                    plane_no=(1.0, 0.0, 0.0),
                    clear_inner=False,
                    clear_outer=False,
                )

    bm_fwd.faces.ensure_lookup_table()
    # Partition faces: aft control surface vs fixed wing
    bm_aft = bmesh.new()
    vmap: dict[int, bmesh.types.BMVert] = {}
    remove_from_fwd = []
    for f in bm_fwd.faces:
        c = f.calc_center_median()
        if x_min + 0.002 <= c.x <= x_max - 0.002 and c.y > y_min and (c - plane_co).dot(plane_no) < -0.001:
            new_verts = []
            for v in f.verts:
                if v.index not in vmap:
                    vmap[v.index] = bm_aft.verts.new(v.co)
                new_verts.append(vmap[v.index])
            try:
                bm_aft.faces.new(new_verts)
            except ValueError:
                pass
            remove_from_fwd.append(f)

    if remove_from_fwd:
        bmesh.ops.delete(bm_fwd, geom=remove_from_fwd, context="FACES")

    # Fill open boundary edges strictly along the cut bay cove/ribs (not root edges),
    # drop any stray non-cove/non-rib face, and triangulate cleanly.
    for bm_part in (bm_fwd, bm_aft):
        boundary = [
            e for e in bm_part.edges
            if e.is_boundary
            and x_min - 0.05 <= 0.5 * (e.verts[0].co.x + e.verts[1].co.x) <= x_max + 0.05
            and (0.5 * (e.verts[0].co + e.verts[1].co) - plane_co).dot(plane_no) < 0.08
            and 0.5 * (e.verts[0].co.y + e.verts[1].co.y) > y_min
        ]
        if boundary:
            res = bmesh.ops.holes_fill(bm_part, edges=boundary, sides=64)
            new_faces = res.get("faces", [])
            bad = [f for f in new_faces if abs(f.normal.z) > 0.65]
            if bad:
                bmesh.ops.delete(bm_part, geom=bad, context="FACES")
            good = [f for f in new_faces if f.is_valid]
            if good:
                bmesh.ops.triangulate(bm_part, faces=good)
        bmesh.ops.recalc_face_normals(bm_part, faces=bm_part.faces)

    bm_fwd.to_mesh(src_obj.data)
    bm_fwd.free()
    src_obj.data.update()

    aft_mesh = bpy.data.meshes.new(aft_name)
    bm_aft.to_mesh(aft_mesh)
    bm_aft.free()
    aft_mesh.update()
    aft_obj = bpy.data.objects.new(aft_name, aft_mesh)
    collection.objects.link(aft_obj)
    if mat is not None:
        aft_obj.data.materials.append(mat)
    for poly in aft_obj.data.polygons:
        poly.use_smooth = True
    es = aft_obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    es.use_edge_angle = True
    es.split_angle = math.radians(36.0)
    es.use_edge_sharp = False
    bpy.ops.object.select_all(action="DESELECT")
    aft_obj.select_set(True)
    bpy.context.view_layer.objects.active = aft_obj
    bpy.ops.object.modifier_apply(modifier=es.name)
    return aft_obj


def fit_leading_edge_pivot(obj: bpy.types.Object) -> Vector:
    """Compute hinge midpoint along the forward-most edge of a separated control surface."""
    pts = [v.co for v in obj.data.vertices]
    xs = [p.x for p in pts]
    x0, x1 = min(xs), max(xs)
    ends = []
    for frac in (0.12, 0.88):
        xt = x0 + frac * (x1 - x0)
        band = [p for p in pts if abs(p.x - xt) < 0.12] or sorted(pts, key=lambda p: abs(p.x - xt))[:12]
        max_y = max(p.y for p in band)
        le = [p for p in band if p.y > max_y - 0.02]
        ends.append(sum(le, Vector()) / len(le))
    return 0.5 * (ends[0] + ends[1])


# ---------------------------------------------------------------------------
# Materials
# ---------------------------------------------------------------------------


def trim_tailplane_elevator_overlap(hull_obj: bpy.types.Object) -> None:
    """Trim MainHull's horizontal stabilizer trailing edge cleanly ahead of ElevatorL/R
    leading-edge hinge (Y=-7.884) and clear only the actual outboard horn-balance notch
    (|X|>2.808, where ElevatorSurfL/R horns begin at |X|=2.815) so ElevatorL/R have
    zero static overlay and zero tip slots without moving their runtime hinge pivot."""
    bm = bmesh.new()
    bm.from_mesh(hull_obj.data)
    bm.faces.ensure_lookup_table()
    # Select only tailplane faces (Y < -6.5, |X| > 0.20, Z in [0.10, 0.55])
    tail_faces = [
        f for f in bm.faces
        if any(abs(v.co.x) > 0.20 and v.co.y < -6.50 and 0.10 < v.co.z < 0.55 for v in f.verts)
    ]
    if tail_faces:
        geom = list({v for f in tail_faces for v in f.verts}) + list({e for f in tail_faces for e in f.edges}) + tail_faces
        bmesh.ops.bisect_plane(
            bm, geom=geom,
            plane_co=(0.0, -7.884, 0.0), plane_no=(0.0, 1.0, 0.0),
            clear_inner=False, clear_outer=False,
        )
        # Bisect cleanly at |X| = 2.808 right inboard of the elevator horn balance (|X| >= 2.815)
        for xb in (-2.808, 2.808):
            hf = [
                f for f in bm.faces
                if any(v.co.y < -7.30 and 0.10 < v.co.z < 0.55 for v in f.verts)
                and min(v.co.x for v in f.verts) <= xb <= max(v.co.x for v in f.verts)
            ]
            if hf:
                g2 = list({v for f in hf for v in f.verts}) + list({e for f in hf for e in f.edges}) + hf
                bmesh.ops.bisect_plane(bm, geom=g2, plane_co=(xb, 0.0, 0.0), plane_no=(1.0, 0.0, 0.0))
        # Bisect at Y = -7.52 for outer horn-balance clearance
        hb_faces = [
            f for f in bm.faces
            if any(abs(v.co.x) >= 2.80 and v.co.y < -7.20 and 0.10 < v.co.z < 0.55 for v in f.verts)
        ]
        if hb_faces:
            g3 = list({v for f in hb_faces for v in f.verts}) + list({e for f in hb_faces for e in f.edges}) + hb_faces
            bmesh.ops.bisect_plane(bm, geom=g3, plane_co=(0.0, -7.52, 0.0), plane_no=(0.0, 1.0, 0.0))

    drop = []
    for f in bm.faces:
        c = f.calc_center_median()
        if not (0.10 < c.z < 0.55 and abs(c.x) > 0.22):
            continue
        if c.y < -7.886:
            drop.append(f)
        elif abs(c.x) > 2.810 and c.y < -7.522:
            drop.append(f)
    if drop:
        bmesh.ops.delete(bm, geom=drop, context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        # Close open trailing-edge cove boundary edges on the trimmed stabilizer
        b_edges = [
            e for e in bm.edges
            if e.is_boundary
            and all(abs(v.co.x) > 0.21 and v.co.y < -7.48 and 0.10 < v.co.z < 0.55 for v in e.verts)
        ]
        if b_edges:
            res = bmesh.ops.holes_fill(bm, edges=b_edges, sides=64)
            bad = [f for f in res.get("faces", []) if abs(f.normal.z) > 0.70]
            if bad:
                bmesh.ops.delete(bm, geom=bad, context="FACES")
            good = [f for f in res.get("faces", []) if f.is_valid]
            if good:
                bmesh.ops.triangulate(bm, faces=good)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(hull_obj.data)
    bm.free()
    hull_obj.data.update()


def create_materials(texture_dir: str, fast: bool = False) -> dict[str, bpy.types.Material]:
    paint_path = os.path.join(texture_dir, "mosquito_paint_albedo.png")
    normal_path = os.path.join(texture_dir, "mosquito_camo_normal.png")
    orm_path = os.path.join(texture_dir, "mosquito_camo_orm.png")

    if not fast:
        for path, rgba in (
            (paint_path, [0.24, 0.27, 0.21, 1.0]),
            (normal_path, [0.5, 0.5, 1.0, 1.0]),
            (orm_path, [1.0, 0.52, 0.02, 1.0]),
        ):
            if not os.path.exists(path):
                img = bpy.data.images.new(os.path.basename(path), 8, 8)
                img.pixels = rgba * 64
                img.filepath_raw = path
                img.file_format = "PNG"
                img.save()

    airframe = (
        material("airframe", (0.24, 0.27, 0.21), roughness=0.52, metallic=0.02)
        if fast
        else image_material(
            "airframe",
            paint_path,
            normal_path,
            roughness=1.0,
            metallic=1.0,
            uv_scale=1.0,
            orm_path=orm_path,
        )
    )
    if not fast:
        for node in airframe.node_tree.nodes:
            if node.type == "NORMAL_MAP":
                node.inputs["Strength"].default_value = 0.85

    return {
        "airframe": airframe,
        "hot_steel": material("hot_steel", (0.11, 0.075, 0.062), roughness=0.52, metallic=0.78),
        "exhaust_bore": material("exhaust_bore", (0.008, 0.008, 0.009), roughness=0.95, metallic=0.0),
        "gun_metal": material("gun_metal", (0.055, 0.058, 0.064), roughness=0.38, metallic=0.82),
        "prop_blade": material("black", (0.016, 0.017, 0.017), roughness=0.50, metallic=0.06),
        "prop_tip": material("prop_tip", (0.78, 0.55, 0.09), roughness=0.48, metallic=0.04),
        "metal_strut": material("metal_strut", (0.165, 0.170, 0.158), roughness=0.44, metallic=0.55),
        "metal_hub": material("metal_hub", (0.180, 0.185, 0.175), roughness=0.40, metallic=0.65),
        "chrome": material("chrome", (0.76, 0.78, 0.80), roughness=0.14, metallic=0.95),
        "tyre": material("tyre", (0.032, 0.031, 0.030), roughness=0.84, metallic=0.0),
        "tyre_tread": material("tyre_tread", (0.060, 0.056, 0.049), roughness=0.93, metallic=0.0),
        "wheel_well": material("wheel_well", (0.133, 0.164, 0.110), roughness=0.68, metallic=0.08, double_sided=True),
        "wheel_well_rib": material("wheel_well_rib", (0.165, 0.185, 0.135), roughness=0.56, metallic=0.22, double_sided=True),
        "hydraulic_brass": material("hydraulic_brass", (0.36, 0.21, 0.075), roughness=0.38, metallic=0.78),
        "dark": material("dark", (0.025, 0.027, 0.028), roughness=0.70, metallic=0.15),
        "frame": material("frame", (0.076, 0.092, 0.063), roughness=0.46, metallic=0.10, double_sided=True),
        "glass": material("perspex", (0.36, 0.48, 0.50), roughness=0.06, metallic=0.04, alpha=0.18, double_sided=True),
        "port_lens": material("port_lens", (0.45, 0.014, 0.010), roughness=0.12, metallic=0.15),
        "starboard_lens": material("starboard_lens", (0.012, 0.30, 0.095), roughness=0.12, metallic=0.15),
        "tail_lens": material("tail_lens", (0.85, 0.84, 0.78), roughness=0.12, metallic=0.10),
        "interior": material("interior", (0.110, 0.140, 0.092), roughness=0.74, metallic=0.04),
        "cockpit_dark": material("cockpit_dark", (0.018, 0.019, 0.018), roughness=0.78, metallic=0.08),
        "leather": material("leather", (0.075, 0.032, 0.018), roughness=0.66, metallic=0.02),
        "canvas": material("canvas", (0.153, 0.130, 0.071), roughness=0.88, metallic=0.0),
        "harness": material("harness", (0.28, 0.25, 0.18), roughness=0.82, metallic=0.0),
        "pilot_suit": material("pilot_suit", (0.042, 0.052, 0.078), roughness=0.80, metallic=0.0),
        "pilot_mae_west": material("pilot_mae_west", (0.62, 0.46, 0.10), roughness=0.76, metallic=0.0),
        "pilot_skin": material("pilot_skin", (0.44, 0.28, 0.20), roughness=0.64, metallic=0.0),
        "pilot_scarf": material("pilot_scarf", (0.72, 0.70, 0.62), roughness=0.74, metallic=0.0),
        "needle": material("needle", (0.84, 0.84, 0.78), roughness=0.42, metallic=0.10),
    }


# ---------------------------------------------------------------------------
# Authentic Mosquito FB Mk VI subtype details
# ---------------------------------------------------------------------------


def build_nose_and_belly_armament(
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> list[bpy.types.Object]:
    """Build 4x .303 Browning upper nose muzzles & ports + 4x 20 mm Hispano Mk II
    belly cannon troughs, blast tubes, and ventral shell-ejection chutes."""
    parts: list[bpy.types.Object] = []

    # 4x .303 Browning nose guns (aligned to JPO nose ports & aircraft.json muzzles)
    for sign in (-1.0, 1.0):
        for idx, (ax, y_breech, y_tip, z_pos) in enumerate((
            (0.082, 3.05, 3.520, -0.158),
            (0.222, 2.94, 3.420, -0.158),
        )):
            px = sign * ax
            parts.append(cylinder_between(
                f"NoseBrowningCollar_{sign:+.0f}_{idx}",
                (px, y_breech + 0.16, z_pos),
                (px, y_breech + 0.25, z_pos),
                0.026, exterior, mats["dark"], vertices=12,
            ))
            parts.append(cylinder_between(
                f"NoseBrowningBarrel_{sign:+.0f}_{idx}",
                (px, y_breech, z_pos),
                (px, y_tip, z_pos),
                0.015, exterior, mats["gun_metal"], vertices=12,
            ))
            parts.append(cylinder_between(
                f"NoseBrowningFlash_{sign:+.0f}_{idx}",
                (px, y_tip - 0.045, z_pos),
                (px, y_tip + 0.008, z_pos),
                0.019, exterior, mats["gun_metal"], vertices=12,
            ))
            parts.append(cylinder_between(
                f"NoseBrowningBore_{sign:+.0f}_{idx}",
                (px, y_tip - 0.005, z_pos),
                (px, y_tip + 0.010, z_pos),
                0.009, exterior, mats["exhaust_bore"], vertices=10,
            ))

    # 4x 20 mm Hispano Mk II belly cannons + troughs + shell chutes
    for sign in (-1.0, 1.0):
        for idx, (ax, y_breech, y_tip, z_pos) in enumerate((
            (0.128, 1.48, 2.095, -0.612),
            (0.296, 1.38, 1.985, -0.612),
        )):
            px = sign * ax
            # Recessed dark trough fairing behind cannon port
            parts.append(box(
                f"HispanoTrough_{sign:+.0f}_{idx}",
                (px, y_breech + 0.12, z_pos + 0.018),
                (0.068, 0.42, 0.042),
                exterior, mats["dark"],
            ))
            parts.append(cylinder_between(
                f"HispanoBarrel_{sign:+.0f}_{idx}",
                (px, y_breech, z_pos),
                (px, y_tip, z_pos),
                0.022, exterior, mats["gun_metal"], vertices=14,
            ))
            parts.append(cylinder_between(
                f"HispanoMuzzle_{sign:+.0f}_{idx}",
                (px, y_tip - 0.055, z_pos),
                (px, y_tip + 0.010, z_pos),
                0.028, exterior, mats["gun_metal"], vertices=14,
            ))
            parts.append(cylinder_between(
                f"HispanoBore_{sign:+.0f}_{idx}",
                (px, y_tip - 0.005, z_pos),
                (px, y_tip + 0.012, z_pos),
                0.014, exterior, mats["exhaust_bore"], vertices=10,
            ))
            # Ventral 20 mm shell-ejection slot under cannon bay
            parts.append(box(
                f"HispanoChute_{sign:+.0f}_{idx}",
                (px, 0.95 - 0.08 * idx, -0.775),
                (0.045, 0.16, 0.018),
                exterior, mats["exhaust_bore"],
            ))

    return parts


def build_merlin_exhausts_and_radiators(
    groups: dict[str, object],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> list[bpy.types.Object]:
    """Build 12x upper/lower shrouded exhaust manifolds per nacelle (6 per bank) +
    dark recessed wing-root radiator matrix cores & exit flaps + chin cooler cores."""
    hw_parts: list[bpy.types.Object] = []

    # Shrouded exhaust manifolds: 6 distinct stubs per bank on both flanks of both nacelles
    # (12 per nacelle = 24 stubs total), nestled in JPO's upper/lower sheet-metal shrouds.
    for sh_isl in groups["exhaust_shrouds"]:
        hw_parts.append(build_mesh_obj(
            "ExhaustShroud", sh_isl["verts"], sh_isl["faces"], exterior, mats["hot_steel"], split_angle_deg=42.0
        ))

    for eng_sign in (-1.0, 1.0):
        ex_x = eng_sign * ENGINE_X
        for flank in (-1.0, 1.0):
            for j in range(6):
                sy = 2.41 - 0.132 * j
                p0 = Vector((ex_x + flank * (0.402 + 0.004 * j), sy, 0.042 - 0.004 * j))
                p1 = Vector((p0.x + flank * 0.065, sy - 0.105, p0.z - 0.006))
                hw_parts.append(cylinder_between(
                    f"ExhaustStub_{eng_sign:+.0f}_{flank:+.0f}_{j}",
                    p0, p1, 0.025, exterior, mats["hot_steel"], vertices=10,
                ))
                hw_parts.append(cylinder_between(
                    f"ExhaustBore_{eng_sign:+.0f}_{flank:+.0f}_{j}",
                    p1 - Vector((flank * 0.01, -0.015, 0.0)),
                    p1 + Vector((flank * 0.005, -0.008, 0.0)),
                    0.016, exterior, mats["exhaust_bore"], vertices=8,
                ))

    # Ventral wing-root radiator exit flaps + nacelle chin cooler cores
    # (Leading-edge radiator housings, cores, shelves & vertical vanes are built in build_wing_root_radiators.)
    for side in (-1.0, 1.0):
        # Ventral radiator exit flap under inboard wing
        hw_parts.append(box(
            f"RadiatorExitFlap_{side:+.0f}",
            (side * 1.30, 0.36, -0.275),
            (1.06, 0.18, 0.016),
            exterior, mats["metal_strut"],
            rotation=(math.radians(-14.0), 0.0, 0.0),
        ))
        # Nacelle chin carburettor/oil-cooler dark matrix
        hw_parts.append(box(
            f"NacelleChinCore_{side:+.0f}",
            (side * 2.47, 1.90, -0.785),
            (0.26, 0.05, 0.11),
            exterior, mats["exhaust_bore"],
        ))
        hw_parts.append(box(
            f"NacelleScoopCore_{side:+.0f}",
            (side * 2.62, 2.46, -0.495),
            (0.06, 0.05, 0.055),
            exterior, mats["exhaust_bore"],
        ))

    for rg_isl in groups["rad_grilles"]:
        hw_parts.append(build_mesh_obj("NacelleChinGrille", rg_isl["verts"], rg_isl["faces"], exterior, mats["metal_strut"], split_angle_deg=42.0))
    for sc_isl in groups["nacelle_scoops"]:
        hw_parts.append(build_mesh_obj("NacelleSideScoop", sc_isl["verts"], sc_isl["faces"], exterior, mats["metal_strut"], split_angle_deg=42.0))

    return hw_parts


def build_propellers_and_spinners(
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[list[bpy.types.Object], list[bpy.types.Object]]:
    """Build smooth 3-blade de Havilland Hydromatic PropellerL/R + painted spinners."""
    spinner_af: list[bpy.types.Object] = []
    prop_empties: list[bpy.types.Object] = []

    for side, sfx in ((-1.0, "L"), (1.0, "R")):
        pivot = Vector((side * ENGINE_X, PROP_Y, ENGINE_Z))
        prop_empty = empty(f"Propeller{sfx}", pivot, exterior)
        prop_empties.append(prop_empty)

        # Smooth 32-segment de Havilland Hydromatic conical-parabolic spinner (Y in [2.600, 3.115])
        sp_profile = [
            (2.600, 0.408),
            (2.645, 0.404),
            (2.725, 0.378),
            (2.830, 0.324),
            (2.935, 0.242),
            (3.025, 0.148),
            (3.090, 0.052),
            (3.115, 0.010),
        ]
        n_seg = 32
        sp_rings = [
            [
                (pivot.x + r * math.cos(math.tau * i / n_seg), sy, pivot.z + r * math.sin(math.tau * i / n_seg))
                for i in range(n_seg)
            ]
            for sy, r in sp_profile
        ]
        spinner = loft(f"Spinner{sfx}", sp_rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=42.0)
        set_part_tag(spinner, 3)
        repivot_and_parent(spinner, pivot, prop_empty)
        spinner_af.append(spinner)

        # Hub collar + 3 twisted broad-chord de Havilland Hydromatic paddle blades
        blade_parts: list[bpy.types.Object] = [
            cylinder(f"PropRootCollar_{sfx}", (pivot.x, PROP_Y - 0.03, pivot.z), 0.18, 0.16, exterior, mats["dark"], axis=(0.0, 1.0, 0.0), vertices=20),
        ]
        tip_parts: list[bpy.types.Object] = []
        blade_stations = [
            (0.28, 0.120, 0.042, 48.0),
            (0.50, 0.210, 0.034, 40.0),
            (0.84, 0.268, 0.028, 33.0),
            (1.22, 0.246, 0.022, 26.0),
            (1.56, 0.204, 0.017, 21.0),
            (1.75, 0.172, 0.014, 19.0),
            (1.77, 0.165, 0.013, 18.5),
            (1.86, 0.115, 0.010, 17.0),
            (PROP_RADIUS, 0.032, 0.006, 16.0),
        ]
        for b_idx in range(3):
            ang = math.pi * 0.5 + b_idx * math.tau / 3.0
            u, v = math.cos(ang), math.sin(ang)
            body_rings = []
            tip_rings = []
            for st_idx, (r, chord, thick, pitch_deg) in enumerate(blade_stations):
                tp = math.tan(math.radians(pitch_deg))
                ring = []
                for k in range(12):
                    a = math.tau * k / 12.0
                    q = chord * 0.5 * math.cos(a)
                    t = thick * 0.5 * math.sin(a)
                    ring.append((
                        pivot.x + r * u - q * v,
                        PROP_Y + tp * q + t,
                        pivot.z + r * v + q * u,
                    ))
                if st_idx <= 6:
                    body_rings.append(ring)
                if st_idx >= 6:
                    tip_rings.append(ring)
            blade_parts.append(loft(f"PropBlade_{sfx}_{b_idx}", body_rings, exterior, mats["prop_blade"], cap_end=False, split_angle_deg=38.0))
            tip_parts.append(loft(f"PropTip_{sfx}_{b_idx}", tip_rings, exterior, mats["prop_tip"], cap_start=False, split_angle_deg=38.0))

        blades_joined = join_meshes(f"PropellerBlades{sfx}", blade_parts, exterior)
        tips_joined = join_meshes(f"PropellerTips{sfx}", tip_parts, exterior)
        repivot_and_parent(blades_joined, pivot, prop_empty)
        repivot_and_parent(tips_joined, pivot, prop_empty)

    return prop_empties, spinner_af


def build_wheel_wells_and_gear(
    groups: dict[str, object],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[list[bpy.types.Object], list[bpy.types.Object]]:
    """Build recessed nacelle wheel wells (liners, ribs, retract jacks, curved bay doors)
    + articulated AftFoldingGear main & tail undercarriage at exact aircraft.json stance."""
    well_hw: list[bpy.types.Object] = []
    bay_door_af: list[bpy.types.Object] = []

    # 1. Nacelle wheel well internals (liners, wing-spar ribs, retract jacks, brass lines)
    #    + smooth painted bay rim collars & aft nacelle fairing closing jagged jpo1703 bay cutouts.
    nacelle_collar_af: list[bpy.types.Object] = []
    for side, sfx in ((-1.0, "L"), (1.0, "R")):
        cx = side * ENGINE_X
        # Bay roof & side walls inside nacelle [Y in -0.62..1.12, Z in -0.66..+0.04]
        well_hw.append(box(f"WheelWellRoof_{sfx}", (cx, 0.25, 0.04), (0.82, 1.76, 0.03), exterior, mats["wheel_well"]))
        well_hw.append(box(f"WheelWellWallIn_{sfx}", (cx - side * 0.40, 0.25, -0.32), (0.024, 1.76, 0.72), exterior, mats["wheel_well"]))
        well_hw.append(box(f"WheelWellWallOut_{sfx}", (cx + side * 0.40, 0.25, -0.32), (0.024, 1.76, 0.72), exterior, mats["wheel_well"]))
        well_hw.append(box(f"WheelWellBulkFwd_{sfx}", (cx, 1.12, -0.34), (0.82, 0.028, 0.70), exterior, mats["wheel_well"]))
        well_hw.append(box(f"WheelWellBulkAft_{sfx}", (cx, -0.62, -0.34), (0.82, 0.028, 0.70), exterior, mats["wheel_well"]))
        for ry in (-0.30, 0.12, 0.54, 0.90):
            well_hw.append(box(f"WheelWellRib_{sfx}_{ry:+.2f}", (cx, ry, 0.00), (0.78, 0.020, 0.055), exterior, mats["wheel_well_rib"]))
        # Hydraulic retract jacks & brass plumbing
        for dx in (-0.18, 0.18):
            well_hw.append(cylinder_between(
                f"RetractJack_{sfx}_{dx:+.2f}",
                (cx + dx, -0.46, -0.10), (cx + dx, 0.76, -0.30),
                0.024, exterior, mats["metal_strut"], vertices=10,
            ))
            well_hw.append(cylinder_between(
                f"RetractPiston_{sfx}_{dx:+.2f}",
                (cx + dx, 0.15, -0.20), (cx + dx, 0.78, -0.32),
                0.015, exterior, mats["chrome"], vertices=10,
            ))
        well_hw.append(tube_from_points(
            f"WellHydLine_{sfx}",
            [(cx - side * 0.34, -0.42, -0.08), (cx - side * 0.35, 0.30, -0.10), (cx - side * 0.32, 0.85, -0.22)],
            0.007, exterior, mats["hydraulic_brass"], resolution=1,
        ))

        # Smooth painted aluminum collar framing the open nacelle wheel-bay rim so jagged
        # raw jpo1703 bay-cutout teeth are completely covered and sealed.
        rim_parts = [
            box(f"WheelWellRimIn_{sfx}", (cx - side * 0.415, 0.25, -0.645), (0.042, 1.78, 0.042), exterior, mats["airframe"]),
            box(f"WheelWellRimOut_{sfx}", (cx + side * 0.415, 0.25, -0.645), (0.042, 1.78, 0.042), exterior, mats["airframe"]),
            box(f"WheelWellRimFwd_{sfx}", (cx, 1.125, -0.665), (0.86, 0.055, 0.055), exterior, mats["airframe"]),
            box(f"WheelWellRimAft_{sfx}", (cx, -0.625, -0.655), (0.86, 0.065, 0.055), exterior, mats["airframe"]),
        ]
        # Full-length streamlined nacelle tail cone extending past the wing trailing edge to Y=-2.33 m
        # (replaces old stubby NacelleAftFairing that stopped at Y=-1.62 m)
        rim_parts.append(build_nacelle_tail_cone(side, sfx, mats, exterior))
        collar = join_meshes(f"WheelWellRim_{sfx}", rim_parts, exterior)
        set_part_tag(collar, 1)
        nacelle_collar_af.append(collar)

    # Curved nacelle bay doors (2 per nacelle; tucked 22% vertically around hinge
    # and parented to GearMainL/R so they retract cleanly in flight)
    port_doors: list[bpy.types.Object] = []
    stbd_doors: list[bpy.types.Object] = []
    z_door_hinge = -0.635
    for idx, bd_isl in enumerate(groups["bay_doors"]):
        tucked_verts = [
            Vector((v.x, v.y, z_door_hinge + (v.z - z_door_hinge) * 0.78))
            for v in bd_isl["verts"]
        ]
        bd_obj = build_mesh_obj(
            f"BayDoor_{idx}", tucked_verts, bd_isl["faces"], exterior, mats["airframe"],
            subsurf_levels=1, crease_angle_deg=34.0, decimate_ratio=0.70, split_angle_deg=38.0,
        )
        set_part_tag(bd_obj, 6)
        (port_doors if bd_isl["ctr"].x < 0 else stbd_doors).append(bd_obj)
        bay_door_af.append(bd_obj)

    # 2. Articulated main gear (`GearMainL/R` -> `GearOleoL/R` -> `GearWheelL/R`)
    # Extract mudguard templates sorted port/starboard
    mudguards = sorted(groups["mudguards"], key=lambda d: d["ctr"].x)

    for idx, (side, sfx) in enumerate(((-1.0, "L"), (1.0, "R"))):
        wx, wy, wz = side * MAIN_WHEEL_POS[0], MAIN_WHEEL_POS[1], MAIN_WHEEL_POS[2]
        pivot = Vector((wx, wy + 0.08, -0.32))
        gear_empty = empty(f"GearMain{sfx}", pivot, exterior)
        side_doors = port_doors if side < 0.0 else stbd_doors
        if side_doors:
            doors_joined = join_meshes(f"GearDoors{sfx}", side_doors, exterior)
            set_part_tag(doors_joined, 6)
            repivot_and_parent(doors_joined, pivot, gear_empty)

        upper_z = -1.32
        upper_y = wy + 0.03
        upper_parts: list[bpy.types.Object] = []
        # Twin A-frame main oleo tubes (+-0.208 m spacing around wheel)
        for dx in (-0.208, 0.208):
            p_top = Vector((wx + dx, pivot.y, pivot.z))
            p_mid = Vector((wx + dx, upper_y, upper_z))
            upper_parts.append(cylinder_between(f"GearUpperLeg_{sfx}_{dx:+.2f}", p_top, p_mid, 0.056, exterior, mats["metal_strut"], vertices=16))
            upper_parts.append(cylinder_between(f"GearGlandCollar_{sfx}_{dx:+.2f}", p_top.lerp(p_mid, 0.92), p_mid, 0.064, exterior, mats["dark"], vertices=14))
            # Aft diagonal retract drag brace
            p_brace_top = Vector((wx + dx, wy - 0.58, -0.22))
            p_brace_bot = p_top.lerp(p_mid, 0.55)
            upper_parts.append(cylinder_between(f"GearDragStrut_{sfx}_{dx:+.2f}", p_brace_top, p_brace_bot, 0.032, exterior, mats["metal_strut"], vertices=10))

        # Horizontal & X-bracing crossbars between twin main legs
        for frac in (0.35, 0.72, 0.95):
            bz = pivot.z + (upper_z - pivot.z) * frac
            by = pivot.y + (upper_y - pivot.y) * frac
            upper_parts.append(cylinder_between(
                f"GearCrossBar_{sfx}_{frac:.2f}",
                (wx - 0.208, by, bz), (wx + 0.208, by, bz),
                0.022, exterior, mats["metal_strut"], vertices=10,
            ))
        # X-brace diagonals
        p_a1 = Vector((wx - 0.205, pivot.y + (upper_y - pivot.y) * 0.40, pivot.z + (upper_z - pivot.z) * 0.40))
        p_a2 = Vector((wx + 0.205, pivot.y + (upper_y - pivot.y) * 0.72, pivot.z + (upper_z - pivot.z) * 0.72))
        p_b1 = Vector((wx + 0.205, p_a1.y, p_a1.z))
        p_b2 = Vector((wx - 0.205, p_a2.y, p_a2.z))
        upper_parts.append(cylinder_between(f"GearXBraceA_{sfx}", p_a1, p_a2, 0.015, exterior, mats["metal_strut"], vertices=8))
        upper_parts.append(cylinder_between(f"GearXBraceB_{sfx}", p_b1, p_b2, 0.015, exterior, mats["metal_strut"], vertices=8))

        # Symmetric curved rubber mudguard strictly over upper-aft quadrant of main tyre
        # (105..175 deg: strictly above axle height so mudguards never clip tyres or tarmac!)
        mg_verts: list[tuple[float, float, float]] = []
        mg_faces: list[tuple[int, int, int, int]] = []
        n_arc = 12
        r_in, r_out, mg_hw = 0.520, 0.534, 0.168
        for k in range(n_arc + 1):
            ang = math.radians(105.0 + k * (70.0 / n_arc))
            ca, sa = math.cos(ang), math.sin(ang)
            mg_verts.extend([
                (wx - mg_hw, wy + r_in * ca, wz + r_in * sa),
                (wx + mg_hw, wy + r_in * ca, wz + r_in * sa),
                (wx + mg_hw, wy + r_out * ca, wz + r_out * sa),
                (wx - mg_hw, wy + r_out * ca, wz + r_out * sa),
            ])
        for k in range(n_arc):
            b0, b1 = k * 4, (k + 1) * 4
            for side_i in range(4):
                s_next = (side_i + 1) % 4
                mg_faces.append((b0 + side_i, b0 + s_next, b1 + s_next, b1 + side_i))
        mg_faces.append((3, 2, 1, 0))
        mg_faces.append((n_arc * 4, n_arc * 4 + 1, n_arc * 4 + 2, n_arc * 4 + 3))
        upper_parts.append(mesh_object(f"Mudguard_{sfx}", mg_verts, mg_faces, exterior, mats["dark"], smooth=True, split_angle_deg=48.0))
        # Mudguard stays attached cleanly to the raised 105..175 deg mudguard arc
        stay_ang_hi = math.radians(136.0)
        stay_ang_lo = math.radians(168.0)
        for dx in (-0.17, 0.17):
            upper_parts.append(cylinder_between(
                f"MudguardStayHi_{sfx}_{dx:+.2f}",
                (wx + dx, upper_y - 0.02, upper_z - 0.06),
                (wx + dx, wy + 0.527 * math.cos(stay_ang_hi), wz + 0.527 * math.sin(stay_ang_hi)),
                0.011, exterior, mats["metal_strut"], vertices=8,
            ))
            upper_parts.append(cylinder_between(
                f"MudguardStayLo_{sfx}_{dx:+.2f}",
                (wx + dx, upper_y - 0.02, upper_z - 0.24),
                (wx + dx, wy + 0.527 * math.cos(stay_ang_lo), wz + 0.527 * math.sin(stay_ang_lo)),
                0.010, exterior, mats["metal_strut"], vertices=8,
            ))

        # Flexible brake hose down port leg
        upper_parts.append(clean_tube(
            f"BrakeHose_{sfx}",
            [(wx - 0.21, pivot.y - 0.04, pivot.z), (wx - 0.21, upper_y - 0.05, upper_z), (wx - 0.18, wy - 0.03, wz + 0.06)],
            0.009, exterior, mats["dark"], resolution=1,
        ))

        upper_joined = join_meshes(f"GearAssembly{sfx}", upper_parts, exterior)
        repivot_and_parent(upper_joined, pivot, gear_empty)

        # Lower sliding chrome oleos & axle (`GearOleoL/R`)
        wheel_center = Vector((wx, wy, wz))
        oleo_empty = empty(f"GearOleo{sfx}", wheel_center, exterior)
        parent_keep(oleo_empty, gear_empty)
        lower_parts = [
            cylinder_between(f"GearAxle_{sfx}", (wx - 0.215, wy, wz), (wx + 0.215, wy, wz), 0.042, exterior, mats["metal_strut"], vertices=12),
        ]
        for dx in (-0.208, 0.208):
            lower_parts.append(cylinder_between(
                f"OleoPiston_{sfx}_{dx:+.2f}",
                (wx + dx, upper_y, upper_z + 0.04),
                (wx + dx, wy, wz),
                0.040, exterior, mats["chrome"], vertices=16,
            ))
            lower_parts.append(cylinder_between(
                f"OleoForkShoe_{sfx}_{dx:+.2f}",
                (wx + dx, wy, wz + 0.06),
                (wx + dx, wy, wz - 0.04),
                0.052, exterior, mats["metal_strut"], vertices=12,
            ))
        oleo_joined = join_meshes(f"GearOleoPiston{sfx}", lower_parts, exterior)
        repivot_and_parent(oleo_joined, wheel_center, oleo_empty)

        # Treaded Dunlop main tyre + ventilated spoked alloy hub (`GearWheelL/R`)
        wheel_empty = empty(f"GearWheel{sfx}", wheel_center, exterior)
        parent_keep(wheel_empty, oleo_empty)
        wheel_parts = _build_detailed_tyre_and_hub(
            f"Main{sfx}", wheel_center, MAIN_WHEEL_RADIUS, MAIN_WHEEL_WIDTH, mats, exterior, spokes=10
        )
        wheel_joined = join_meshes(f"GearTyreHub{sfx}", wheel_parts, exterior)
        repivot_and_parent(wheel_joined, wheel_center, wheel_empty)

    # 3. Tail Landing Gear (`GearTail` -> `GearWheelTail`) at exact aircraft.json contact
    tail_pivot = Vector((0.0, TAIL_WHEEL_POS[1] + 0.05, -0.10))
    tail_empty = empty("GearTail", tail_pivot, exterior)
    tail_center = Vector(TAIL_WHEEL_POS)
    tail_fork_top = Vector((0.0, tail_center.y + 0.01, tail_center.z + 0.24))
    tail_parts = [
        cylinder_between("TailUpperStrut", tail_pivot, tail_fork_top + Vector((0.0, 0.0, 0.12)), 0.036, exterior, mats["metal_strut"], vertices=14),
        cylinder_between("TailDustBoot", tail_pivot.lerp(tail_fork_top, 0.55), tail_fork_top + Vector((0.0, 0.0, 0.08)), 0.042, exterior, mats["dark"], vertices=12),
        cylinder_between("TailChromePiston", tail_fork_top + Vector((0.0, 0.0, 0.10)), tail_fork_top, 0.026, exterior, mats["chrome"], vertices=12),
        cylinder_between("TailDragBrace", (0.0, tail_pivot.y + 0.34, -0.18), tail_pivot.lerp(tail_fork_top, 0.45), 0.018, exterior, mats["metal_strut"], vertices=10),
        cylinder_between("TailForkCrown", (-0.095, tail_fork_top.y, tail_fork_top.z), (0.095, tail_fork_top.y, tail_fork_top.z), 0.024, exterior, mats["metal_strut"], vertices=10),
        cylinder_between("TailForkL", (-0.092, tail_fork_top.y, tail_fork_top.z), (-0.092, tail_center.y, tail_center.z), 0.020, exterior, mats["metal_strut"], vertices=10),
        cylinder_between("TailForkR", (0.092, tail_fork_top.y, tail_fork_top.z), (0.092, tail_center.y, tail_center.z), 0.020, exterior, mats["metal_strut"], vertices=10),
        cylinder_between("TailAxle", (-0.098, tail_center.y, tail_center.z), (0.098, tail_center.y, tail_center.z), 0.020, exterior, mats["metal_strut"], vertices=10),
    ]
    tail_joined = join_meshes("GearAssemblyTail", tail_parts, exterior)
    repivot_and_parent(tail_joined, tail_pivot, tail_empty)

    tail_wheel_empty = empty("GearWheelTail", tail_center, exterior)
    parent_keep(tail_wheel_empty, tail_empty)
    tail_wheel_parts = _build_detailed_tyre_and_hub(
        "Tail", tail_center, TAIL_WHEEL_RADIUS, TAIL_WHEEL_WIDTH, mats, exterior, spokes=6
    )
    tail_wheel_joined = join_meshes("GearTyreHubTail", tail_wheel_parts, exterior)
    repivot_and_parent(tail_wheel_joined, tail_center, tail_wheel_empty)

    return well_hw, bay_door_af, nacelle_collar_af


def _build_detailed_tyre_and_hub(
    suffix: str,
    center: Vector,
    r_outer: float,
    width: float,
    mats: dict[str, bpy.types.Material],
    collection: bpy.types.Collection,
    spokes: int = 8,
) -> list[bpy.types.Object]:
    """Build smooth treaded Dunlop tyre + ventilated hub + axle caps."""
    half_w = width * 0.5
    r_rim = r_outer * 0.48
    tread_g = 0.006 if r_outer > 0.30 else 0.004
    prof = [
        (-half_w * 0.72, r_rim, False),
        (-half_w * 0.88, r_rim + 0.014, False),
        (-half_w * 0.99, r_rim + 0.052, False),
        (-half_w * 0.96, r_outer - 0.036, False),
        (-half_w * 0.78, r_outer - 0.009, True),
        (-half_w * 0.52, r_outer - tread_g, True),
        (-half_w * 0.25, r_outer, True),
        (0.0, r_outer - tread_g, True),
        (half_w * 0.25, r_outer, True),
        (half_w * 0.52, r_outer - tread_g, True),
        (half_w * 0.78, r_outer - 0.009, True),
        (half_w * 0.96, r_outer - 0.036, False),
        (half_w * 0.99, r_rim + 0.052, False),
        (half_w * 0.88, r_rim + 0.014, False),
        (half_w * 0.72, r_rim, False),
    ]
    n_rad = 32 if r_outer > 0.30 else 24
    n_p = len(prof)
    verts = []
    for i in range(n_rad):
        ang = math.tau * i / n_rad
        ca, sa = math.cos(ang), math.sin(ang)
        for xo, r, _ in prof:
            verts.append((center.x + xo, center.y + r * ca, center.z + r * sa))
    faces = []
    tread_flags = []
    for i in range(n_rad):
        ni = (i + 1) % n_rad
        for j in range(n_p - 1):
            a = i * n_p + j
            b = i * n_p + j + 1
            c = ni * n_p + j + 1
            d = ni * n_p + j
            faces.append((a, b, c, d))
            tread_flags.append(prof[j][2] and prof[j + 1][2])
    tyre_obj = mesh_object(f"GearTyre_{suffix}", verts, faces, collection, mats["tyre"], smooth=True, split_angle_deg=55.0)
    tyre_obj.data.materials.append(mats["tyre_tread"])
    for poly, is_tr in zip(tyre_obj.data.polygons, tread_flags):
        if is_tr:
            poly.material_index = 1

    parts: list[bpy.types.Object] = [
        tyre_obj,
        cylinder(f"GearRim_{suffix}", center, r_rim + 0.004, width * 0.84, collection, mats["metal_hub"], axis=(1.0, 0.0, 0.0), vertices=24),
    ]
    for sx in (-1.0, 1.0):
        hx = center.x + sx * (half_w * 0.76)
        parts.append(cylinder(f"GearHubRecess_{suffix}_{sx:+.0f}", (hx - sx * 0.01, center.y, center.z), r_rim * 0.78, 0.016, collection, mats["dark"], axis=(1.0, 0.0, 0.0), vertices=18))
        parts.append(cylinder(f"GearAxleCap_{suffix}_{sx:+.0f}", (hx + sx * 0.008, center.y, center.z), r_rim * 0.26, 0.032, collection, mats["metal_strut"], axis=(1.0, 0.0, 0.0), vertices=12))
        for k in range(spokes):
            ang = math.tau * k / spokes
            p0 = Vector((hx + sx * 0.004, center.y + r_rim * 0.25 * math.cos(ang), center.z + r_rim * 0.25 * math.sin(ang)))
            p1 = Vector((hx + sx * 0.006, center.y + r_rim * 0.82 * math.cos(ang), center.z + r_rim * 0.82 * math.sin(ang)))
            parts.append(cylinder_between(f"GearSpoke_{suffix}_{sx:+.0f}_{k}", p0, p1, 0.011 if r_outer > 0.30 else 0.007, collection, mats["metal_hub"], vertices=8))
    return parts


# ---------------------------------------------------------------------------
# Framed Flat Armoured Windscreen + Blown Canopy (`Canopy` + `CanopyHood`)
# + Detailed Two-Seat Exterior Cockpit (`CanopyFrameLegacy`) + `CockpitInterior`
# ---------------------------------------------------------------------------


def build_mosquito_canopy(
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> None:
    """Build Mosquito FB Mk VI flat armoured windscreen + blown side-blister hood
    aligned cleanly to mosquito-fb6_cockpit.glb CANOPY datum."""
    rings = [[(x, y(station), z) for x, z in ring] for station, ring in CANOPY_SECTIONS]
    canopy_root = empty("Canopy", (0.0, y(2.42), 0.72), exterior)

    # 1. Fixed forward windscreen (j=0) + rear glazing (j=3, 4) -> child of Canopy
    fixed_verts: list[tuple[float, float, float]] = []
    fixed_faces: list[tuple[int, ...]] = []
    wind_name_faces: list[tuple[str, list[tuple[float, float, float]], list[tuple[int, ...]]]] = []

    for j in (0, 3, 4):
        a, b = rings[j], rings[j + 1]
        if j == 0:
            # Single planar FlatWindscreen across center indices 1..5 + flanking side quarter windows
            wind_name_faces.append(("FlatWindscreen", [a[1], a[5], b[5], b[1]], [(0, 1, 2, 3)]))
            for i in (0, 5):
                off = len(fixed_verts)
                fixed_verts.extend([a[i], a[i + 1], b[i + 1], b[i]])
                fixed_faces.append((off, off + 1, off + 2, off + 3))
            continue
        for i in range(6):
            pts = [a[i], a[i + 1], b[i + 1], b[i]]
            off = len(fixed_verts)
            fixed_verts.extend(pts)
            fixed_faces.append((off, off + 1, off + 2, off + 3))

    for wname, wpts, wfaces in wind_name_faces:
        wobj = mesh_object(wname, wpts, wfaces, exterior, mats["glass"], smooth=False)
        parent_keep(wobj, canopy_root)
    fixed_glass = mesh_object("CanopyFixedGlass", fixed_verts, fixed_faces, exterior, mats["glass"], smooth=True, split_angle_deg=26.0)
    parent_keep(fixed_glass, canopy_root)

    # Fixed windscreen & rear canopy frames
    fixed_frame_parts: list[bpy.types.Object] = []
    # Lower sill skirt sealing windscreen foot onto fuselage deck
    fixed_frame_parts.append(clean_tube("WindscreenFootBow", rings[0], 0.020, exterior, mats["frame"], resolution=1))
    fixed_frame_parts.append(clean_tube("WindscreenMainBow", rings[1], 0.020, exterior, mats["frame"], resolution=1))
    fixed_frame_parts.append(clean_tube("RearCanopyArch", rings[4], 0.015, exterior, mats["frame"], resolution=1))
    fixed_frame_parts.append(clean_tube("RearCanopyTail", rings[5], 0.014, exterior, mats["frame"], resolution=1))
    # Rear fairing collar between rings[5] and fuselage spine
    rear_collar = [(x * 1.02, py - 0.14, pz - 0.05) for x, py, pz in rings[5]]
    fixed_frame_parts.append(loft("RearCanopyFairing", [rings[5], rear_collar], exterior, mats["frame"], cap_start=False, cap_end=True))
    for i in (0, 1, 5, 6):
        fixed_frame_parts.append(clean_tube(f"WindscreenPost_{i}", [rings[0][i], rings[1][i]], 0.016, exterior, mats["frame"], resolution=1))
        fixed_frame_parts.append(clean_tube(f"RearRail_{i}", [rings[3][i], rings[4][i], rings[5][i]], 0.014, exterior, mats["frame"], resolution=1))
    # Side-sill sealing skirts under rings[0..5] tucked deeply behind ExteriorSkin cutout lip
    for side_idx in (0, 6):
        pts_sill = [r[side_idx] for r in rings]
        pts_low = [
            (p[0] * (0.86 if idx in (0, 5) else 0.92), p[1], min(p[2] - 0.185, 0.440))
            for idx, p in enumerate(pts_sill)
        ]
        fixed_frame_parts.append(loft(f"CanopySillSkirt_{side_idx}", [pts_sill, pts_low], exterior, mats["frame"], cap_start=True, cap_end=True))
    # Forward nose-deck coaming skirt under windscreen foot (rings[0]) sealed into nose deck
    fwd_lip = [(x * 0.96, py + 0.04, pz - 0.115) for x, py, pz in rings[0]]
    fixed_frame_parts.append(loft("WindscreenDeckSkirt", [rings[0], fwd_lip], exterior, mats["frame"], cap_start=True, cap_end=True))

    fixed_frames_joined = join_meshes("CanopyFixedFrame", fixed_frame_parts, exterior)
    parent_keep(fixed_frames_joined, canopy_root)

    # 2. Central framed canopy hood (`CanopyHood` -> `CanopyHoodGlass` + `CanopyHoodFrame`)
    hood_pivot = Vector((0.0, y(2.47), 0.78))
    hood_empty = empty("CanopyHood", hood_pivot, exterior)
    parent_keep(hood_empty, canopy_root)

    hood_verts: list[tuple[float, float, float]] = []
    hood_faces: list[tuple[int, ...]] = []
    for j in (1, 2):
        a, b = rings[j], rings[j + 1]
        for i in range(6):
            pts = [a[i], a[i + 1], b[i + 1], b[i]]
            off = len(hood_verts)
            if j == 2 and i in (0, 5):
                # Mosquito blown side observation blister (+-0.095 m lateral bulge)
                c = tuple(sum(p[k] for p in pts) / 4.0 for k in range(3))
                bulge = (c[0] + (-0.095 if i == 0 else 0.095), c[1], c[2])
                hood_verts.extend(pts + [bulge])
                hood_faces.extend((off + k, off + (k + 1) % 4, off + 4) for k in range(4))
            else:
                hood_verts.extend(pts)
                hood_faces.append((off, off + 1, off + 2, off + 3))

    hood_glass = mesh_object("CanopyHoodGlass", hood_verts, hood_faces, exterior, mats["glass"], smooth=True, split_angle_deg=26.0)
    repivot_and_parent(hood_glass, hood_pivot, hood_empty)

    hood_frame_parts = [
        clean_tube("HoodFrontBow", rings[2], 0.015, exterior, mats["frame"], resolution=1),
        clean_tube("HoodAftBow", rings[3], 0.016, exterior, mats["frame"], resolution=1),
    ]
    for i in (0, 1, 5, 6):
        hood_frame_parts.append(clean_tube(f"HoodRail_{i}", [rings[1][i], rings[2][i], rings[3][i]], 0.014, exterior, mats["frame"], resolution=1))
    # Overhead escape-hatch cross-brace along arched crown index 3
    hood_frame_parts.append(cylinder_between("HoodTopHatchBar", (0.0, rings[2][3][1], rings[2][3][2]), (0.0, rings[3][3][1], rings[3][3][2]), 0.012, exterior, mats["frame"], vertices=8))
    hood_frame_joined = join_meshes("CanopyHoodFrame", hood_frame_parts, exterior)
    repivot_and_parent(hood_frame_joined, hood_pivot, hood_empty)


def build_exterior_cockpit_legacy(
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> bpy.types.Object:
    """Detailed two-seat Mosquito cockpit visible through clear glazing in exterior
    views (`CanopyFrameLegacy`, automatically hidden in hero cockpit view)."""
    parts: list[bpy.types.Object] = [
        box("ExtFloor", (0.0, 0.98, -0.26), (0.76, 1.32, 0.03), exterior, mats["interior"]),
        box("ExtBulkheadAft", (0.0, 0.31, 0.24), (0.76, 0.035, 0.98), exterior, mats["interior"]),
        box("ExtBulkheadFwd", (0.0, 1.66, 0.14), (0.76, 0.035, 0.80), exterior, mats["interior"]),
        box("ExtWallL", (-0.42, 0.98, 0.16), (0.04, 1.32, 0.80), exterior, mats["interior"]),
        box("ExtWallR", (0.42, 0.98, 0.16), (0.04, 1.32, 0.80), exterior, mats["interior"]),
        box("ExtCoaming", (0.0, 1.56, 0.76), (0.68, 0.18, 0.06), exterior, mats["cockpit_dark"], rotation=(math.radians(-10.0), 0.0, 0.0)),
        box("ExtMainPanel", (0.0, 1.52, 0.56), (0.74, 0.04, 0.36), exterior, mats["cockpit_dark"], rotation=(math.radians(-6.0), 0.0, 0.0)),
        # Pilot seat (port) + Navigator staggered seat (starboard)
        box("ExtPilotPan", (-0.238, 0.79, 0.06), (0.36, 0.34, 0.06), exterior, mats["interior"]),
        box("ExtPilotBack", (-0.238, 0.62, 0.36), (0.36, 0.05, 0.52), exterior, mats["interior"], rotation=(math.radians(8.0), 0.0, 0.0)),
        box("ExtPilotHeadrest", (-0.238, 0.58, 0.68), (0.18, 0.05, 0.12), exterior, mats["leather"]),
        box("ExtNavPan", (0.234, 0.71, 0.04), (0.36, 0.34, 0.06), exterior, mats["canvas"]),
        box("ExtNavBack", (0.234, 0.54, 0.32), (0.36, 0.05, 0.46), exterior, mats["canvas"], rotation=(math.radians(8.0), 0.0, 0.0)),
        # Navigator chart desk & aft wireless set
        box("ExtNavDesk", (0.226, 1.18, 0.42), (0.32, 0.28, 0.03), exterior, mats["cockpit_dark"]),
        box("ExtRadioBox", (0.312, 0.48, 0.49), (0.24, 0.18, 0.14), exterior, mats["cockpit_dark"]),
        # Mk II* Reflector sight & spade-grip control column
        box("ExtSightBody", (-0.238, 1.50, 0.80), (0.08, 0.10, 0.07), exterior, mats["cockpit_dark"]),
        box("ExtSightGlass", (-0.238, 1.49, 0.87), (0.09, 0.008, 0.07), exterior, mats["glass"], rotation=(math.radians(38.0), 0.0, 0.0)),
        cylinder_between("ExtControlCol", (-0.238, 1.24, -0.15), (-0.238, 1.19, 0.40), 0.020, exterior, mats["metal_strut"], vertices=10),
        cylinder("ExtSpadeGrip", (-0.238, 1.19, 0.46), 0.075, 0.022, exterior, mats["cockpit_dark"], axis=(0.0, 1.0, 0.0), vertices=16),
    ]
    for side in (-1.0, 1.0):
        parts.append(box(f"ExtPilotHarness_{side:+.0f}", (-0.238 + side * 0.10, 0.65, 0.42), (0.038, 0.020, 0.36), exterior, mats["harness"], rotation=(math.radians(18.0), 0.0, 0.0)))
    for gx, gz in ((-0.26, 0.66), (-0.14, 0.72), (-0.03, 0.72), (0.08, 0.72), (-0.12, 0.60), (0.09, 0.60)):
        parts.append(cylinder(f"ExtGauge_{gx:+.2f}_{gz:.2f}", (gx, 1.50, gz), 0.038, 0.02, exterior, mats["metal_strut"], axis=(0.0, 1.0, 0.0), vertices=16))

    # Seated 1944 RAF Two-Seat Crew: Pilot (port, X=-0.238) & Navigator (staggered starboard, X=+0.234)
    def _add_raf_crewman(tag: str, cx: float, cy: float, cz_hip: float,
                         hand_l: tuple[float, float, float], hand_r: tuple[float, float, float],
                         head_z_offset: float = 0.0) -> None:
        parts.append(cylinder_between(f"{tag}Torso", (cx, cy - 0.02, cz_hip), (cx, cy + 0.01, cz_hip + 0.43),
                                      0.128, exterior, mats["pilot_suit"], vertices=10))
        parts.append(box(f"{tag}Shoulders", (cx, cy + 0.01, cz_hip + 0.41), (0.31, 0.15, 0.11), exterior, mats["pilot_suit"]))
        parts.append(box(f"{tag}MaeWestCollar", (cx, cy + 0.03, cz_hip + 0.46), (0.20, 0.15, 0.055), exterior, mats["pilot_mae_west"]))
        for s in (-1.0, 1.0):
            parts.append(box(f"{tag}MaeWestLobe_{s:+.0f}", (cx + s * 0.072, cy + 0.095, cz_hip + 0.28),
                             (0.088, 0.070, 0.21), exterior, mats["pilot_mae_west"], rotation=(math.radians(-6.0), 0.0, 0.0)))
            parts.append(box(f"{tag}Harness_{s:+.0f}", (cx + s * 0.076, cy + 0.125, cz_hip + 0.29),
                             (0.030, 0.020, 0.30), exterior, mats["harness"], rotation=(math.radians(-6.0), 0.0, 0.0)))
            parts.append(cylinder_between(f"{tag}Thigh_{s:+.0f}",
                                          (cx + s * 0.082, cy + 0.04, cz_hip - 0.01),
                                          (cx + s * 0.088, cy + 0.32, cz_hip - 0.03),
                                          0.054, exterior, mats["pilot_suit"], vertices=8))
        # Left & right arms reaching controls / chart desk
        elbow_l = (cx - 0.145, cy + 0.18, cz_hip + 0.25)
        elbow_r = (cx + 0.145, cy + 0.18, cz_hip + 0.25)
        parts.append(cylinder_between(f"{tag}ArmL_Up", (cx - 0.14, cy + 0.02, cz_hip + 0.39), elbow_l, 0.038, exterior, mats["pilot_suit"], vertices=6))
        parts.append(cylinder_between(f"{tag}ArmL_Fore", elbow_l, hand_l, 0.032, exterior, mats["pilot_suit"], vertices=6))
        parts.append(cylinder(f"{tag}GloveL", hand_l, 0.028, 0.055, exterior, mats["leather"], axis=(0.0, 1.0, 0.0), vertices=6))
        parts.append(cylinder_between(f"{tag}ArmR_Up", (cx + 0.14, cy + 0.02, cz_hip + 0.39), elbow_r, 0.038, exterior, mats["pilot_suit"], vertices=6))
        parts.append(cylinder_between(f"{tag}ArmR_Fore", elbow_r, hand_r, 0.032, exterior, mats["pilot_suit"], vertices=6))
        parts.append(cylinder(f"{tag}GloveR", hand_r, 0.028, 0.055, exterior, mats["leather"], axis=(0.0, 1.0, 0.0), vertices=6))

        # Scarf, neck, Type C leather flying helmet, Mk VIII goggles & Type G oxygen mask
        hz0 = cz_hip + 0.48 + head_z_offset
        parts.append(cylinder(f"{tag}Scarf", (cx, cy + 0.02, hz0), 0.068, 0.048, exterior, mats["pilot_scarf"], axis=(0.0, 0.0, 1.0), vertices=8))
        parts.append(cylinder(f"{tag}Neck", (cx, cy + 0.03, hz0 + 0.04), 0.046, 0.056, exterior, mats["pilot_skin"], axis=(0.0, 0.0, 1.0), vertices=8))
        head_rings = []
        for dh, rx, ry in (
            (0.035, 0.064, 0.074), (0.095, 0.090, 0.104),
            (0.165, 0.080, 0.092), (0.214, 0.024, 0.028),
        ):
            head_rings.append([(cx + rx * math.cos(a), cy + 0.035 + ry * math.sin(a), hz0 + dh)
                               for a in (math.tau * i / 10 for i in range(10))])
        parts.append(loft(f"{tag}Helmet", head_rings, exterior, mats["leather"], cap_start=True, cap_end=True, split_angle_deg=45.0))
        for s in (-1.0, 1.0):
            parts.append(cylinder(f"{tag}GoggleFrame_{s:+.0f}", (cx + s * 0.029, cy + 0.128, hz0 + 0.140),
                                  0.022, 0.016, exterior, mats["metal_hub"], axis=(0.0, 1.0, 0.0), vertices=8))
            parts.append(cylinder(f"{tag}GoggleLens_{s:+.0f}", (cx + s * 0.029, cy + 0.134, hz0 + 0.140),
                                  0.017, 0.012, exterior, mats["cockpit_dark"], axis=(0.0, 1.0, 0.0), vertices=8))
        parts.append(loft(f"{tag}OxyMask", [
            [(cx + 0.036 * math.cos(a), cy + 0.126, hz0 + 0.080 + 0.034 * math.sin(a))
             for a in (math.tau * i / 8 for i in range(8))],
            [(cx + 0.022 * math.cos(a), cy + 0.168, hz0 + 0.068 + 0.020 * math.sin(a))
             for a in (math.tau * i / 8 for i in range(8))],
        ], exterior, mats["cockpit_dark"], cap_start=True, cap_end=True, split_angle_deg=45.0))

    # Port pilot (head crown Z ≈ 0.895, cleanly inside canopy crown Z=0.985)
    _add_raf_crewman("Pilot", -0.238, 0.72, 0.20, (-0.37, 1.12, 0.44), (-0.238, 1.18, 0.46))
    # Staggered starboard navigator/observer (head crown Z ≈ 0.865, hands at chart desk)
    _add_raf_crewman("Nav", 0.234, 0.64, 0.17, (0.14, 1.12, 0.45), (0.31, 1.14, 0.45))
    return join_meshes("CanopyFrameLegacy", parts, exterior)


def build_fallback_cockpit(cockpit: bpy.types.Collection, mats: dict[str, bpy.types.Material]) -> None:
    """Lightweight fallback CockpitInterior + Needle* contract nodes for --legacy-cockpit."""
    root = empty("CockpitInterior", (0.0, 1.17, 0.58), cockpit)
    parts = [
        box("FallbackPanel", (0.0, 1.54, 0.62), (0.74, 0.04, 0.30), cockpit, mats["cockpit_dark"]),
        box("FallbackCoaming", (0.0, 1.56, 0.78), (0.70, 0.16, 0.05), cockpit, mats["prop_blade"]),
    ]
    static_mesh = join_meshes("FallbackStatic", parts, cockpit)
    parent_keep(static_mesh, root)
    for idx, name in enumerate((
        "NeedleAirspeed", "NeedleAltimeter", "NeedleRpm",
        "NeedleManifold", "NeedleCoolant", "NeedleFuel", "NeedleOil",
    )):
        x = (-1.5 + (idx % 4)) * 0.095
        z = 0.70 - (idx // 4) * 0.11
        n_obj = gauge_needle(name, (x, 1.51, z), 0.034, cockpit, mats["needle"])
        parent_keep(n_obj, root)


# ---------------------------------------------------------------------------
# 4K Geometry Buffer Baking (Position, Normal, PartTag)
# ---------------------------------------------------------------------------


def bake_geometry_buffers(objects: list[bpy.types.Object], out_dir: str, size: int = 4096) -> None:
    """Bake 4K UV-space world Position, Normal, and PartTag buffers via Cycles EMIT."""
    import numpy as np

    bpy.ops.object.select_all(action="DESELECT")
    dups: list[bpy.types.Object] = []
    for obj in objects:
        if obj.type != "MESH" or not obj.data.uv_layers:
            continue
        dup = obj.copy()
        dup.data = obj.data.copy()
        bpy.context.scene.collection.objects.link(dup)
        dup.data.transform(obj.matrix_world)
        dup.matrix_world = Matrix.Identity(4)
        dups.append(dup)

    assert dups, "No textured objects to bake geometry buffers from"
    bpy.ops.object.select_all(action="DESELECT")
    for d in dups:
        d.select_set(True)
    bpy.context.view_layer.objects.active = dups[0]
    bpy.ops.object.join()
    proxy = bpy.context.view_layer.objects.active
    proxy.name = "_BakeGeometryProxy"

    scene = bpy.context.scene
    prev_engine = scene.render.engine
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    scene.render.bake.margin = 12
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
        print(f"[mosquito] baked {out_npy} ({arr.shape})")

    def setup_pos(nodes, links, emit):
        geom = nodes.new("ShaderNodeNewGeometry")
        add = nodes.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        add.inputs[1].default_value = (12.0, 12.0, 12.0)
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
    zip_path = root / "art" / "reference-models" / "mosquito-jpo1703" / "source" / "mos.zip"
    model_dir = root / "game" / "assets" / "aircraft" / ID / "model"
    source_dir = root / "art" / "aircraft" / ID
    texture_dir = model_dir / "textures"
    texture_dir.mkdir(parents=True, exist_ok=True)
    source_dir.mkdir(parents=True, exist_ok=True)

    # 1. Extract & classify islands from CC BY 4.0 jpo1703 Mosquito base mesh
    groups = extract_jpo_assets(str(zip_path))

    # 2. Rebuild cleanly into Iron Skies collections & contract nodes
    reset_scene()
    exterior = new_collection("EXTERIOR")
    cockpit = new_collection("COCKPIT")
    mats = create_materials(str(texture_dir), fast=fast)

    # --- Main Hull (fuselage + inboard wings + fixed tailplane + fixed fin) ---
    hull_obj = build_mesh_obj(
        "MainHull",
        groups["main_hull"]["verts"],
        groups["main_hull"]["faces"],
        exterior,
        mats["airframe"],
        subsurf_levels=1,
        crease_angle_deg=34.0,
        decimate_ratio=0.76,
        split_angle_deg=180.0,
    )
    sculpt_cockpit_opening(hull_obj)
    trim_tailplane_elevator_overlap(hull_obj)

    # Shared straight trailing-edge flap hinge axis across inboard (|X| 0.74..1.91) and
    # outboard (|X| 2.96..4.44) segments: forward sweep +0.3081 m/m follows the straight
    # Mosquito wing trailing edge (+0.3248 m/m), clears the wing-root NO STEP stencil
    # (Y=-1.62) and gear.toml loft (Y>=-0.92), and lines up cleanly with AileronSurfL/R
    # (|X| 4.45..7.72, axis Y=-0.785 at |X|=4.45).
    FLAP_X0, FLAP_X1 = 0.74, 4.44
    FLAP_AXIS_Y0, FLAP_AXIS_Y1 = -1.96, -0.82

    def _flap_axis_y(ax: float) -> float:
        return FLAP_AXIS_Y0 + (FLAP_AXIS_Y1 - FLAP_AXIS_Y0) * (ax - FLAP_X0) / (FLAP_X1 - FLAP_X0)

    # Isolate aft fuselage + tailplane (Y < -5.0) before cutting inboard flaps out of
    # MainHull so rebuild_trailing_surface cannot touch tailplane faces (spec 0122),
    # and sample the uncut inboard wing envelope (Y > -3.5) cleanly on both sides.
    bm_hull = bmesh.new()
    bm_hull.from_mesh(hull_obj.data)
    bm_hull.faces.ensure_lookup_table()
    bm_aft = bmesh.new()
    aft_vmap: dict[int, bmesh.types.BMVert] = {}
    aft_faces = [f for f in bm_hull.faces if f.calc_center_median().y < -5.0]
    for f in aft_faces:
        nvs = []
        for v in f.verts:
            if v.index not in aft_vmap:
                aft_vmap[v.index] = bm_aft.verts.new(v.co)
            nvs.append(aft_vmap[v.index])
        try:
            bm_aft.faces.new(nvs)
        except ValueError:
            pass
    if aft_faces:
        bmesh.ops.delete(bm_hull, geom=aft_faces, context="FACES")
        bmesh.ops.delete(bm_hull, geom=[v for v in bm_hull.verts if not v.link_faces], context="VERTS")
    bm_hull.to_mesh(hull_obj.data)
    bm_hull.free()
    hull_obj.data.update()

    aft_mesh = bpy.data.meshes.new("MainHullAftTmp")
    bm_aft.to_mesh(aft_mesh)
    bm_aft.free()
    aft_mesh.update()
    hull_aft_tmp = bpy.data.objects.new("MainHullAftTmp", aft_mesh)
    exterior.objects.link(hull_aft_tmp)
    hull_aft_tmp.data.materials.append(mats["airframe"])
    for poly in hull_aft_tmp.data.polygons:
        poly.use_smooth = True

    bm_env = bmesh.new()
    bm_env.from_mesh(hull_obj.data)
    bm_env.faces.ensure_lookup_table()
    far_aft = [f for f in bm_env.faces if f.calc_center_median().y <= -3.5]
    if far_aft:
        bmesh.ops.delete(bm_env, geom=far_aft, context="FACES")
    env_mesh = bpy.data.meshes.new("MainHullWingEnvTmp")
    bm_env.to_mesh(env_mesh)
    bm_env.free()
    hull_env_tmp = bpy.data.objects.new("MainHullWingEnvTmp", env_mesh)
    exterior.objects.link(hull_env_tmp)

    flap_in_fit = {}
    for sfx, side in (("L", -1.0), ("R", 1.0)):
        flap_in_fit[sfx] = rebuild_trailing_surface(
            f"FlapIn{sfx}", side, 0.74, 1.91,
            _flap_axis_y(0.74), _flap_axis_y(1.91),
            [hull_obj], [hull_env_tmp], exterior, mats["airframe"],
            cove_name=f"FlapInCove{sfx}", gap=0.008, end_gap=0.010,
            n_span=10, n_chord=8, split_angle_deg=36.0, line_is_axis=True,
        )
    bpy.data.objects.remove(hull_env_tmp, do_unlink=True)
    hull_obj = join_meshes(
        "MainHull",
        [hull_obj, hull_aft_tmp, flap_in_fit["L"].cove, flap_in_fit["R"].cove],
        exterior,
    )
    # Re-weld only the temporary Y=-5.0 fuselage split ring (never touching flap coves)
    bm_weld = bmesh.new()
    bm_weld.from_mesh(hull_obj.data)
    aft_ring_verts = [v for v in bm_weld.verts if -5.6 < v.co.y < -4.4]
    if aft_ring_verts:
        bmesh.ops.remove_doubles(bm_weld, verts=aft_ring_verts, dist=1e-4)
    bm_weld.to_mesh(hull_obj.data)
    bm_weld.free()
    hull_obj.data.update()

    # Apply EdgeSplit to MainHull after inboard flap rebuild
    bpy.ops.object.select_all(action="DESELECT")
    hull_obj.select_set(True)
    bpy.context.view_layer.objects.active = hull_obj
    es = hull_obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    es.use_edge_angle = True
    es.split_angle = math.radians(38.0)
    es.use_edge_sharp = False
    bpy.ops.object.modifier_apply(modifier=es.name)
    set_part_tag(hull_obj, 0)

    # --- Nacelles (subdivided smoothly & aligned to exact aircraft.json engine axes) ---
    nac_l = build_mesh_obj(
        "NacelleL", groups["nacelle_l"]["verts"], groups["nacelle_l"]["faces"],
        exterior, mats["airframe"], subsurf_levels=1, crease_angle_deg=34.0, decimate_ratio=0.76, split_angle_deg=38.0,
    )
    nac_r = build_mesh_obj(
        "NacelleR", groups["nacelle_r"]["verts"], groups["nacelle_r"]["faces"],
        exterior, mats["airframe"], subsurf_levels=1, crease_angle_deg=34.0, decimate_ratio=0.76, split_angle_deg=38.0,
    )
    align_nacelle_front_to_engine(nac_l, -1.0)
    align_nacelle_front_to_engine(nac_r, 1.0)
    trim_nacelle_aft_lower(nac_l)
    trim_nacelle_aft_lower(nac_r)
    set_part_tag(nac_l, 1)
    set_part_tag(nac_r, 1)

    # --- Outer Wings + Outboard Flaps + Ailerons ---
    ow_l = build_mesh_obj(
        "OuterWingL", groups["outer_wing_l"]["verts"], groups["outer_wing_l"]["faces"],
        exterior, mats["airframe"], subsurf_levels=1, crease_angle_deg=34.0, split_angle_deg=180.0,
    )
    ow_r = build_mesh_obj(
        "OuterWingR", groups["outer_wing_r"]["verts"], groups["outer_wing_r"]["faces"],
        exterior, mats["airframe"], subsurf_levels=1, crease_angle_deg=34.0, split_angle_deg=180.0,
    )

    # Outboard flaps (|X| 2.96..4.44) share the exact straight hinge axis of FlapInL/R,
    # leaving a 1 cm solid structural rib ahead of AileronSurfL/R (|X| 4.45..7.72) so
    # both coves stay watertight and AileronL/R geometry/hinge stays untouched.
    flap_out_fit = {}
    ail_fit = {}
    for sfx, wing, side in (("L", ow_l, -1.0), ("R", ow_r, 1.0)):
        wing_env = bpy.data.objects.new(f"OuterWingEnvTmp_{sfx}", wing.data.copy())
        exterior.objects.link(wing_env)
        f_res = rebuild_trailing_surface(
            f"FlapOut{sfx}", side, 2.96, 4.44,
            _flap_axis_y(2.96), _flap_axis_y(4.44),
            [wing], [wing_env], exterior, mats["airframe"],
            cove_name=f"FlapOutCove{sfx}", gap=0.008, end_gap=0.010,
            n_span=12, n_chord=8, split_angle_deg=36.0, line_is_axis=True,
        )
        y_root, y_tip = chord_fraction_hinge([wing_env], side, 4.45, 7.72, 0.76, y_probe=0.20)
        a_res = rebuild_trailing_surface(
            f"AileronSurf{sfx}", side, 4.45, 7.72, y_root, y_tip,
            [wing], [wing_env], exterior, mats["airframe"],
            cove_name=f"WingCove{sfx}", n_span=20, n_chord=10,
        )
        bpy.data.objects.remove(wing_env, do_unlink=True)
        join_meshes(wing.name, [wing, f_res.cove, a_res.cove], exterior)
        flap_out_fit[sfx] = f_res
        ail_fit[sfx] = a_res
    aileron_l, aileron_r = ail_fit["L"].obj, ail_fit["R"].obj

    for ow in (ow_l, ow_r):
        bpy.ops.object.select_all(action="DESELECT")
        ow.select_set(True)
        bpy.context.view_layer.objects.active = ow
        es_ow = ow.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        es_ow.use_edge_angle = True
        es_ow.split_angle = math.radians(36.0)
        es_ow.use_edge_sharp = False
        bpy.ops.object.modifier_apply(modifier=es_ow.name)
        set_part_tag(ow, 1)

    # Parent split inboard + outboard flaps under FlapL / FlapR empties placed squarely
    # on their common 3D hinge line (zero runtime pivot offset).
    for sfx, sign in (("L", -1.0), ("R", 1.0)):
        in_res = flap_in_fit[sfx]
        out_res = flap_out_fit[sfx]
        f_in, f_out = in_res.obj, out_res.obj
        set_part_tag(f_in, 5)
        set_part_tag(f_out, 5)
        flap_pivot = 0.5 * (in_res.pivot + out_res.pivot)
        flap_axis = (in_res.pivot - out_res.pivot).normalized()
        if flap_axis.x < 0.0:
            flap_axis = -flap_axis
        flap_empty = empty(f"Flap{sfx}", flap_pivot, exterior)
        repivot_and_parent(f_in, flap_pivot, flap_empty)
        repivot_and_parent(f_out, flap_pivot, flap_empty)
        print(
            f"[mosquito] Flap{sfx} common Godot axis: {godot_axis(flap_axis)}, "
            f"pivot_bl={tuple(round(c, 4) for c in flap_pivot)}"
        )

    # Parent ailerons + aileron mass-balance horns under AileronL / AileronR
    horns_l = [build_mesh_obj(f"AilHornL_{i}", h["verts"], h["faces"], exterior, mats["metal_strut"], split_angle_deg=40.0)
               for i, h in enumerate(groups["aileron_horns"]) if h["ctr"].x < 0]
    horns_r = [build_mesh_obj(f"AilHornR_{i}", h["verts"], h["faces"], exterior, mats["metal_strut"], split_angle_deg=40.0)
               for i, h in enumerate(groups["aileron_horns"]) if h["ctr"].x >= 0]
    for sfx, ail, horns in (("L", aileron_l, horns_l), ("R", aileron_r, horns_r)):
        set_part_tag(ail, 2)
        ail_pivot = ail_fit[sfx].pivot.copy()  # on the straight hinge axis (runtime pivot 0)
        ail_empty = empty(f"Aileron{sfx}", ail_pivot, exterior)
        repivot_and_parent(ail, ail_pivot, ail_empty)
        if horns:
            hj = join_meshes(f"AileronHorns{sfx}", horns, exterior)
            repivot_and_parent(hj, ail_pivot, ail_empty)

    # --- Elevators & Rudder ---
    for sfx, e_isl in (("L", groups["elevator_l"]), ("R", groups["elevator_r"])):
        el_obj = build_mesh_obj(
            f"ElevatorSurf{sfx}", e_isl["verts"], e_isl["faces"],
            exterior, mats["airframe"], subsurf_levels=1, crease_angle_deg=34.0, decimate_ratio=0.72, split_angle_deg=34.0,
        )
        set_part_tag(el_obj, 2)
        el_pivot = fit_leading_edge_pivot(el_obj)
        el_empty = empty(f"Elevator{sfx}", el_pivot, exterior)
        repivot_and_parent(el_obj, el_pivot, el_empty)

    rud_obj = build_mesh_obj(
        "RudderSurface", groups["rudder"]["verts"], groups["rudder"]["faces"],
        exterior, mats["airframe"], subsurf_levels=1, crease_angle_deg=34.0, decimate_ratio=0.72, split_angle_deg=34.0,
    )
    set_part_tag(rud_obj, 2)
    rud_y = max(v.co.y for v in rud_obj.data.vertices) - 0.05
    rud_z = 0.5 * (min(v.co.z for v in rud_obj.data.vertices) + max(v.co.z for v in rud_obj.data.vertices))
    rud_pivot = Vector((0.0, rud_y, rud_z))
    rud_empty = empty("Rudder", rud_pivot, exterior)
    repivot_and_parent(rud_obj, rud_pivot, rud_empty)

    # --- Subtype details: Nose/Belly guns, Exhausts, Swept Wing-Root Radiators, Oil Coolers ---
    gun_hw = build_nose_and_belly_armament(mats, exterior)
    merlin_hw = build_merlin_exhausts_and_radiators(groups, mats, exterior)
    rad_af, rad_hw = build_wing_root_radiators(mats, exterior)
    merlin_hw.extend(rad_hw)

    oil_af = [
        build_mesh_obj(
            f"OilCoolerScoop_{i}", oc["verts"], oc["faces"],
            exterior, mats["airframe"], subsurf_levels=1, crease_angle_deg=34.0, split_angle_deg=38.0,
        )
        for i, oc in enumerate(groups["oil_coolers"])
    ]
    for o in oil_af:
        set_part_tag(o, 1)

    # --- Propellers & Spinners (`PropellerL/R`) ---
    _, spinner_af = build_propellers_and_spinners(mats, exterior)

    # --- Wheel Wells & Landing Gear ---
    well_hw, bay_door_af, nacelle_collar_af = build_wheel_wells_and_gear(groups, mats, exterior)

    # --- Extra exterior details: bomb-bay seams, pitot, aerial mast/wires, DF loop, nav lights ---
    extra_hw: list[bpy.types.Object] = []
    # Ventral bomb-bay doors & center seam (Y in [-1.50, +0.90])
    for bx in (-0.36, 0.0, 0.36):
        extra_hw.append(cylinder_between(f"BombBaySeam_{bx:+.2f}", (bx, -1.50, -0.82), (bx, 0.90, -0.80), 0.008, exterior, mats["dark"], vertices=8))
    # Port outer-wing pitot probe
    extra_hw.append(cylinder_between("PitotMast", (-6.25, 0.88, 0.32), (-6.25, 1.02, 0.32), 0.009, exterior, mats["metal_strut"], vertices=8))
    extra_hw.append(cylinder_between("PitotHead", (-6.25, 1.02, 0.32), (-6.25, 1.32, 0.32), 0.007, exterior, mats["chrome"], vertices=8))
    # Dorsal mast + wire to fin tip + DF loop
    extra_hw.append(cylinder_between("AerialMast", (0.0, -0.68, 0.72), (0.0, -0.75, 1.24), 0.015, exterior, mats["dark"], vertices=10))
    extra_hw.append(cylinder_between("AerialWireFin", (0.0, -0.75, 1.23), (0.0, -6.82, 2.08), 0.004, exterior, mats["dark"], vertices=6))
    extra_hw.append(cylinder("DFLoopFairing", (0.0, -1.85, 0.65), 0.075, 0.045, exterior, mats["dark"], axis=(1.0, 0.0, 0.0), vertices=16))
    # Rudder hinges, tailplane control horns & fin tip mast
    for i, rh in enumerate(groups["rudder_hinges"]):
        extra_hw.append(build_mesh_obj(f"RudderHinge_{i}", rh["verts"], rh["faces"], exterior, mats["metal_strut"], split_angle_deg=40.0))
    for i, th in enumerate(groups["tailplane_horns"]):
        extra_hw.append(build_mesh_obj(f"TailHorn_{i}", th["verts"], th["faces"], exterior, mats["metal_strut"], split_angle_deg=40.0))
    if groups["fin_mast"] is not None:
        extra_hw.append(build_mesh_obj("FinTipMast", groups["fin_mast"]["verts"], groups["fin_mast"]["faces"], exterior, mats["dark"], split_angle_deg=40.0))
    # Wingtip & tail navigation lights
    extra_hw.append(cylinder("NavLightL", (-8.22, 0.50, 0.43), 0.026, 0.055, exterior, mats["port_lens"], axis=(0.0, 1.0, 0.0), vertices=10))
    extra_hw.append(cylinder("NavLightR", (8.22, 0.50, 0.43), 0.026, 0.055, exterior, mats["starboard_lens"], axis=(0.0, 1.0, 0.0), vertices=10))
    extra_hw.append(cylinder("NavLightTail", (0.0, -8.81, 0.44), 0.020, 0.036, exterior, mats["tail_lens"], axis=(0.0, 1.0, 0.0), vertices=10))

    # --- Consolidate static painted airframe into `ExteriorSkin` (required by AircraftVisual.SetTwinCockpitSkin) ---
    static_skin_parts = [hull_obj, ow_l, ow_r, nac_l, nac_r] + rad_af + oil_af + nacelle_collar_af
    join_meshes("ExteriorSkin", static_skin_parts, exterior)
    join_meshes("ExteriorHardware", gun_hw + merlin_hw + well_hw + extra_hw, exterior)

    # --- Canopy (`Canopy` + `CanopyHood`) + `CanopyFrameLegacy` + `CockpitInterior` ---
    build_mosquito_canopy(mats, exterior)
    build_exterior_cockpit_legacy(mats, exterior)
    build_fallback_cockpit(cockpit, mats)

    # --- Contract Empties ---
    empty("DamageSmokeAnchor", (0.0, -0.60, 0.47), exterior)
    empty("FuselageCenter", (0.0, 0.0, 0.0), exterior)

    # 3. Single 4K non-overlapping UV atlas for all `airframe` surfaces + UVs for hardware.
    # GUARD: Never run atlas_unwrap() or pack stale textures when fast=True!
    # Unpacking/repacking UVs without rebaking 4K textures scrambles markings across the airframe.
    all_meshes = [
        obj for obj in collection_objects(exterior) + collection_objects(cockpit)
        if obj.type == "MESH"
    ]
    painted = textured_objects(collection_objects(exterior), "airframe")
    ao_path = str(texture_dir / "mosquito_camo_ao.png")
    if not fast:
        atlas_unwrap(painted, margin=0.0045)
        others = [obj for obj in all_meshes if obj not in painted]
        uv_unwrap_all(others)

        # 4. Bake 2K Cycles AO + 4K world geometry buffers, then synthesise 4K PBR maps
        cache_dir = os.path.expanduser("~/.cache/iron-skies/agy-mosquito/skin_bake")
        os.makedirs(cache_dir, exist_ok=True)
        bake_atlas_ao(painted, ao_path, size=2048)
        shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))
        bake_geometry_buffers(painted, cache_dir, size=4096)

        subprocess.run(
            [
                "python3",
                str(Path(__file__).resolve().parent / "build_mosquito_fb6_skin.py"),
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
    else:
        print("[mosquito] AIRCRAFT_FAST=1: skipping atlas_unwrap and 4K texture bake (geometry-only output; do not commit)")
        uv_unwrap_all(all_meshes)

    # Remove temporary bake attribute so glTF export stays clean
    for obj in collection_objects(exterior):
        if obj.type == "MESH" and (attr := obj.data.color_attributes.get("part_tag")):
            obj.data.color_attributes.remove(attr)

    # 5. Scene metadata, save .blend, and export LOD0 GLB
    scene = bpy.context.scene
    scene["aircraft_id"] = ID
    scene["display_name"] = "de Havilland Mosquito FB Mk VI"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG"
    scene["model_variant"] = "Mosquito FB Mk VI (487 Sqn RNZAF EG-F HX922, CC BY 4.0 jpo1703 base)"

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
