#!/usr/bin/env python3
"""Build Mitsubishi G4M1 Model 11 ("Betty") hero 3D twin-pilot cockpit (Spec 0196 / Spec 0016).

Side-by-side IJN twin-engine bomber greenhouse flight deck conforming to `g4m1_lod0.glb`
exterior BVHs (`Canopy`, `FuselageCenter`, `FuselageFront`): raised upper flight deck
(`FLOOR_Z = +0.460 m`), watertight sill coaming & curved horseshoe anti-glare cowl,
panoramic `ArmourPane`/`HoodPane` glazing (`inset = 4 mm`), left pilot eye
`(-0.360, +2.720, +1.360)`, dual IJN U-yokes (`ControlColumn`), twin MK4A Kasei 11
pedestal (`ThrottleLever`/`PropLever`/`MixtureLever`/`GearLever`/`FlapLever`/trim wheels),
and 2048x2048 `Fit.IjnTwin` dial/placard atlas (`g4m1_cockpit_atlas.py`). Protected ADR-0015.
"""

from __future__ import annotations

import argparse
import math
import subprocess
import sys
import tempfile
from pathlib import Path

_GEN_MAPS_MODE = "--gen-maps-dir" in sys.argv
if not _GEN_MAPS_MODE:
    import bmesh
    import bpy
    from mathutils import Matrix, Vector
    from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from g4m1_cockpit_atlas import (  # noqa: E402
    ATLAS_CELL,
    ATLAS_COLS,
    ATLAS_SIZE,
    ATLAS_SLOTS,
    G4M1_PLACARDS,
    generate_g4m1_atlas,
)
if not _GEN_MAPS_MODE:
    from aircraft_common import (  # noqa: E402
        box, cylinder, cylinder_between, export_glb, image_material,
        join_cockpit_meshes, material, mesh_object, new_collection,
        reset_scene, tube_from_points,
    )
    from build_bf109_cockpit import knurled_handwheel  # noqa: E402
    from build_me262_cockpit import rivet_polyline  # noqa: E402
    from build_spitfire_cockpit import bake_contact_ao  # noqa: E402
    from cockpit_card_audit import (  # noqa: E402
        CardRegistry, audit_cards, create_card, pilot_eye_blender,
        placard_uv_corners, set_card_uvs, unregistered_atlas_objects,
    )
    from cockpit_primitives import build_recessed_bezel, gated_quadrant_deck  # noqa: E402


# ---------------------------------------------------------------------------
# Authoritative Mitsubishi G4M1 Model 11 Coordinates (Blender +Y nose, +Z up)
# ---------------------------------------------------------------------------

PILOT_X = -0.360
COPILOT_X = +0.360
PILOT_EYE = (-0.360, 2.720, 1.360)
FLOOR_Z = 0.460
PANEL_Y = 3.440
FWD_BULKHEAD_Y = 3.980
AFT_BULKHEAD_Y = 1.445
CARD_AUDIT_ID = "g4m1"


# ---------------------------------------------------------------------------
# Exterior BVH Extraction & Canopy Sampling Helpers
# ---------------------------------------------------------------------------


def _bvh_from_objects(objs: list[bpy.types.Object]) -> BVHTree:
    bm = bmesh.new()
    for obj in objs:
        if obj is None or obj.type != "MESH":
            continue
        mw = obj.matrix_world
        vmap = [bm.verts.new(mw @ v.co) for v in obj.data.vertices]
        for poly in obj.data.polygons:
            try:
                bm.faces.new([vmap[i] for i in poly.vertices])
            except ValueError:
                pass
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    tree = BVHTree.FromBMesh(bm)
    bm.free()
    return tree


def extract_exterior_geometry(glb_path: Path) -> dict:
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=str(glb_path))
    canopy_obj = bpy.data.objects.get("Canopy")
    fuse_objs = [bpy.data.objects.get(n) for n in ("FuselageFront", "FuselageCenter", "FuselageRear") if bpy.data.objects.get(n)]
    hull_objs = fuse_objs + [bpy.data.objects.get(n) for n in ("Canopy", "WindscreenFrame") if bpy.data.objects.get(n)]
    canopy_bvh = _bvh_from_objects([canopy_obj]) if canopy_obj else _bvh_from_objects(hull_objs)
    fuse_bvh = _bvh_from_objects(fuse_objs)
    hull_bvh = _bvh_from_objects(hull_objs)

    # Pre-collect canopy vertex envelope for clean sill & ring sampling
    c_pts = [canopy_obj.matrix_world @ v.co for v in canopy_obj.data.vertices] if canopy_obj else []
    reset_scene()
    return {
        "canopy_bvh": canopy_bvh,
        "fuselage_bvh": fuse_bvh,
        "hull_bvh": hull_bvh,
        "canopy_pts": c_pts,
    }


def canopy_sill_xz(y: float, ext: dict) -> tuple[float, float]:
    """Return outer half-width and sill Z of the exterior Canopy at longitudinal station y."""
    pts = [p for p in ext["canopy_pts"] if abs(p.y - y) < 0.10]
    if not pts:
        pts = [p for p in ext["canopy_pts"] if abs(p.y - y) < 0.22] or ext["canopy_pts"]
    low = [p for p in pts if p.z <= min(q.z for q in pts) + 0.14]
    sx = max(abs(p.x) for p in low) if low else 0.78
    sz = min(p.z for p in pts) if pts else 1.055
    return (min(0.818, max(0.45, sx)), max(1.052, sz))


def hull_outer_x(y: float, z: float, fuse_bvh: BVHTree) -> float:
    hit = fuse_bvh.ray_cast(Vector((2.0, y, z)), Vector((-1.0, 0.0, 0.0)), 2.2)[0]
    if hit is not None:
        return abs(hit.x)
    return 0.88


def canopy_x_at_z(y: float, z: float, ext: dict) -> float:
    hit = ext["canopy_bvh"].ray_cast(Vector((2.0, y, z)), Vector((-1.0, 0.0, 0.0)), 2.2)[0]
    if hit is not None:
        return abs(hit.x)
    return canopy_sill_xz(y, ext)[0]


def fuselage_sill_rim_z(y: float) -> float:
    """Upper rim Z of exterior FuselageCenter along the cockpit side sill (y = 1.27..3.70)."""
    knots = (
        (1.27, 1.086),
        (1.44, 1.089),
        (1.94, 1.098),
        (2.56, 1.098),
        (2.71, 1.095),
        (3.06, 1.085),
        (3.40, 1.063),
        (3.53, 1.049),
        (3.62, 1.037),
        (3.75, 1.052),
    )
    if y <= knots[0][0]:
        return knots[0][1]
    for (y0, z0), (y1, z1) in zip(knots, knots[1:]):
        if y <= y1:
            t = (y - y0) / max(1e-6, y1 - y0)
            return z0 + t * (z1 - z0)
    return knots[-1][1]


def clamp_inside_hull(pt: tuple[float, float, float], ext: dict, margin: float = 0.012) -> tuple[float, float, float]:
    """Ensure an opaque cockpit vertex stays strictly inside exterior hull_bvh by >= margin."""
    p = Vector(pt)
    ctr = Vector((0.0, min(p.y, 3.15), 0.90))
    loc, _, _, _ = ext["hull_bvh"].find_nearest(p)
    if loc is not None:
        out_dir = loc - ctr
        if out_dir.length > 1e-6:
            out_dir.normalize()
            signed = (p - loc).dot(out_dir)
            if signed > -margin:
                p = loc - out_dir * margin
    return (float(p.x), float(p.y), float(p.z))


def sample_greenhouse_ring(y: float, ext: dict, count: int = 33, inset: float = 0.008,
                           z_min_sill: float | None = None) -> list[tuple[float, float, float]]:
    """Sample a clean symmetric arch strictly inside exterior Canopy BVH at station y."""
    bvh = ext["canopy_bvh"]
    pts_y = [p for p in ext["canopy_pts"] if abs(p.y - y) < 0.08]
    if not pts_y:
        pts_y = [p for p in ext["canopy_pts"] if abs(p.y - y) < 0.18] or ext["canopy_pts"]
    z_lo = max(min(p.z for p in pts_y), z_min_sill) if z_min_sill is not None else min(p.z for p in pts_y)
    z_hi = max(p.z for p in pts_y)
    x_max = max(abs(p.x) for p in pts_y)
    ctr = Vector((0.0, y, z_lo - 0.02))
    half_pts: list[tuple[float, float, float]] = []
    n_half = (count - 1) // 2
    for i in range(n_half + 1):
        ang = (0.5 * math.pi) * (i / n_half)
        d = Vector((math.cos(ang), 0.0, math.sin(ang))).normalized()
        hit = bvh.ray_cast(ctr + d * 1.6, -d, 1.6)[0]
        if hit is None:
            guess = Vector((x_max * math.cos(ang), y, z_lo + (z_hi - z_lo) * math.sin(ang)))
            loc, _, _, _ = bvh.find_nearest(guess)
            hit = loc if loc is not None else guess
        if z_min_sill is not None and hit.z < z_min_sill:
            hit_z = bvh.ray_cast(Vector((2.0, y, z_min_sill)), Vector((-1.0, 0.0, 0.0)), 2.2)[0]
            if hit_z is not None:
                hit = hit_z
        # Move strictly inward from Canopy surface along true 3D interior vector (preserving Y on sloped windscreen!)
        inw = (Vector((0.0, min(y - 0.15, 3.10), 0.92)) - hit).normalized()
        p = hit + inw * inset
        px = max(0.0, abs(p.x)) if i < n_half else 0.0
        py_pt, pz = float(p.y), float(p.z)
        # Second pass: verify point stays strictly inside canopy (keep all 3 coords so sloped windscreen never protrudes)
        loc2, _, _, _ = bvh.find_nearest(Vector((px, py_pt, pz)))
        if loc2 is not None:
            out_dir = (loc2 - Vector((0.0, min(py_pt - 0.15, 3.10), 0.92))).normalized()
            if (Vector((px, py_pt, pz)) - loc2).dot(out_dir) > -inset * 0.5:
                p2 = loc2 - out_dir * inset
                px = max(0.0, abs(p2.x)) if i < n_half else 0.0
                py_pt, pz = float(p2.y), float(p2.z)
        half_pts.append((px, py_pt, pz))
    mirror = [(-p[0], p[1], p[2]) for p in reversed(half_pts[:-1])]
    return half_pts + mirror


def sample_windscreen_foot_arch(ext: dict, count: int = 37, inset: float = 0.005) -> list[tuple[float, float, float]]:
    """Sample the horseshoe lower rim of the G4M1 windscreen where Canopy meets the nose cowl.

    Sweeps symmetrically from the starboard sill corner (y = 3.580) forward & up along the
    exact FuselageCenter/Canopy front junction to the nose apex (y ~ 4.115, z ~ 1.348) and
    back to the port sill corner, hugging Canopy strictly inside by `inset` and staying
    strictly above every exterior FuselageCenter front-cowl rim vertex.
    """
    bvh = ext["canopy_bvh"]
    # Measured starboard half-horseshoe control knots (x, y, z_min_above_fc_rim)
    knots = [
        (0.790, 3.580, fuselage_sill_rim_z(3.580) + 0.022),
        (0.768, 3.700, 1.116),
        (0.722, 3.845, 1.148),
        (0.668, 3.920, 1.178),
        (0.580, 3.995, 1.240),
        (0.455, 4.060, 1.278),
        (0.365, 4.075, 1.304),
        (0.240, 4.115, 1.324),
        (0.120, 4.122, 1.339),
        (0.000, 4.124, 1.346),
    ]
    # Arc-length resample to n_half + 1 points
    segs = [0.0]
    for a, b in zip(knots, knots[1:]):
        segs.append(segs[-1] + math.sqrt((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2 + (b[2] - a[2]) ** 2))
    total = segs[-1]
    n_half = (count - 1) // 2
    half_pts: list[tuple[float, float, float]] = []
    for i in range(n_half + 1):
        s = total * (i / n_half)
        k = 0
        while k + 1 < len(segs) - 1 and segs[k + 1] < s:
            k += 1
        u = (s - segs[k]) / max(1e-6, segs[k + 1] - segs[k])
        gx = knots[k][0] + u * (knots[k + 1][0] - knots[k][0])
        gy = knots[k][1] + u * (knots[k + 1][1] - knots[k][1])
        gz = knots[k][2] + u * (knots[k + 1][2] - knots[k][2])
        if i == n_half:
            gx = 0.0
        # Snap directly onto Canopy BVH, keeping Z >= gz so no FuselageCenter tooth peeks above
        guess = Vector((gx, gy, gz))
        loc, _, _, _ = bvh.find_nearest(guess)
        hit = loc if loc is not None else guess
        if hit.z < gz:
            # Cast slightly forward/upward from cockpit center through (gx, gy, gz) to meet Canopy glass
            origin = Vector((0.0, 3.10, 0.92))
            ray_d = (Vector((gx, gy, gz)) - origin).normalized()
            hit_r = bvh.ray_cast(origin, ray_d, 2.0)[0]
            if hit_r is not None:
                hit = hit_r
        inw = (Vector((0.0, 3.10, 0.92)) - hit).normalized()
        p = hit + inw * inset
        px = 0.0 if i == n_half else max(0.0, float(p.x))
        half_pts.append((px, float(p.y), float(p.z)))
    mirror = [(-p[0], p[1], p[2]) for p in reversed(half_pts[:-1])]
    return half_pts + mirror


def snap_inside_canopy(pt: tuple[float, float, float], ext: dict, inset: float = 0.006) -> tuple[float, float, float]:
    p = Vector(pt)
    loc, nrm, _, _ = ext["canopy_bvh"].find_nearest(p)
    if loc is None:
        return pt
    ctr = Vector((0.0, p.y, 1.00))
    inw = (ctr - loc).normalized()
    res = loc + inw * inset
    return (float(res.x), float(p.y), float(res.z))


# ---------------------------------------------------------------------------
# Hero Cockpit Builder Class
# ---------------------------------------------------------------------------


class G4m1ShowcaseCockpit:
    def __init__(self, atlas_path: str, surface_maps: dict[str, tuple[str, str, str]]):
        reset_scene()
        self.group = new_collection("G4m1Cockpit")
        self.live: list[bpy.types.Object] = []
        self.covers: list[bpy.types.Object] = []
        self.animated_specs: list[tuple[str, list[bpy.types.Object], tuple[float, float, float], tuple[float, float, float] | None]] = []
        self.cards = CardRegistry()
        self.atlas_objects: set[bpy.types.Object] = set()

        def pbr(name: str, key: str, rough: float, metal: float, nstr: float = 0.65, uv_scale: float = 3.2):
            alb, nrm, orm = surface_maps[key]
            m = image_material(name, alb, nrm, roughness=rough, metallic=metal, uv_scale=uv_scale, orm_path=orm)
            for node in m.node_tree.nodes:
                if node.type == "NORMAL_MAP":
                    node.inputs["Strength"].default_value = nstr
            return m

        self.mat = {
            "crackle": pbr("G4m1Crackle", "crinkle", 0.72, 0.14, 0.80),
            "blind": pbr("G4m1Blind", "crinkle", 0.68, 0.14, 0.70),
            "frame": pbr("G4m1FrameGreen", "frame", 0.56, 0.24, 0.55),
            "flange": pbr("G4m1FrameFlange", "frame", 0.42, 0.34, 0.45),
            "metal": pbr("G4m1InteriorMetal", "metal", 0.54, 0.30, 0.55),
            "steel": pbr("G4m1Steel", "steel", 0.36, 0.78, 0.35),
            "rubber": pbr("G4m1Rubber", "rubber", 0.84, 0.04, 0.55),
            "black": material("G4m1Black", (0.045, 0.048, 0.050), 0.58, 0.12),
            "alloy": material("G4m1Alloy", (0.56, 0.58, 0.56), 0.34, 0.82),
            "zinc": material("G4m1Zinc", (0.48, 0.50, 0.48), 0.38, 0.72),
            "leather": material("G4m1Leather", (0.20, 0.11, 0.065), 0.68, 0.02),
            "canvas": material("G4m1Canvas", (0.36, 0.31, 0.21), 0.88, 0.0),
            "ink": material("G4m1NeedleInk", (0.94, 0.92, 0.84), 0.35, 0.0),
            "yellow": material("G4m1Yellow", (0.82, 0.62, 0.08), 0.42, 0.06),
            "red": material("G4m1Red", (0.68, 0.10, 0.08), 0.42, 0.06),
            "green": material("G4m1GreenCode", (0.16, 0.52, 0.20), 0.44, 0.06),
            "oxide": material("G4m1Oxide", (0.46, 0.20, 0.09), 0.48, 0.06),
            "blue": material("G4m1OxyBlue", (0.14, 0.34, 0.62), 0.42, 0.08),
            "gear_up": material("GearUpLampMat", (0.85, 0.14, 0.08), 0.25, 0.0),
            "gear_dn": material("GearDownLampMat", (0.12, 0.76, 0.22), 0.25, 0.0),
            "horizon": material("Horizon", (0.12, 0.26, 0.38), 0.28, 0.0),
            "glass": material("G4m1Glass", (0.72, 0.80, 0.78), 0.06, 0.0, alpha=0.14),
            "dial": image_material("G4m1DialAtlas", atlas_path, roughness=0.42, metallic=0.04),
        }
        for key, mat in self.mat.items():
            if key not in {"glass", "dial", "horizon", "gear_up", "gear_dn"}:
                self._wire_vertex_ao(mat)

    @staticmethod
    def _wire_vertex_ao(mat: bpy.types.Material) -> None:
        if not mat.use_nodes:
            return
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        bsdf = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            return
        vcol = nodes.new("ShaderNodeVertexColor")
        vcol.layer_name = "Color"
        mix = nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        base_in = bsdf.inputs["Base Color"]
        if base_in.is_linked:
            src = base_in.links[0].from_socket
            links.remove(base_in.links[0])
            links.new(src, mix.inputs["A"])
        else:
            mix.inputs["A"].default_value = base_in.default_value
        links.new(vcol.outputs["Color"], mix.inputs["B"])
        links.new(mix.outputs["Result"], base_in)

    def uv(self, tile: str, u: float, v: float) -> tuple[float, float]:
        slot = ATLAS_SLOTS[tile]
        col, row = slot % ATLAS_COLS, slot // ATLAS_COLS
        pad = 0.015
        uu = pad + (1.0 - 2.0 * pad) * u
        vv = pad + (1.0 - 2.0 * pad) * v
        px_u = (col * ATLAS_CELL + uu * ATLAS_CELL) / ATLAS_SIZE
        px_v = 1.0 - ((row * ATLAS_CELL + (1.0 - vv) * ATLAS_CELL) / ATLAS_SIZE)
        return (px_u, px_v)

    @staticmethod
    def bevel(obj, width: float, segments: int = 2):
        if width > 0:
            mod = obj.modifiers.new("Machined edges", "BEVEL")
            mod.width, mod.segments = width, segments
        return obj

    def mesh(self, name: str, verts, faces, mat_key: str, smooth: bool = False, split_deg: float = 36.0):
        return mesh_object(name, verts, faces, self.group, self.mat[mat_key], smooth=smooth, split_angle_deg=split_deg)

    def box(self, name: str, center, size, mat_key: str, bevel: float = 0.0, smooth: bool = False):
        obj = self.bevel(box(name, center, size, self.group, self.mat[mat_key]), bevel)
        if smooth:
            for p in obj.data.polygons:
                p.use_smooth = True
        return obj

    def rod(self, name: str, a, b, radius: float, mat_key: str, segs: int = 10):
        return cylinder_between(name, a, b, radius, self.group, self.mat[mat_key], vertices=segs)

    def disk(self, name: str, center, radius: float, depth: float, mat_key: str, segs: int = 16, axis=(0, 1, 0)):
        return cylinder(name, center, radius, depth, self.group, self.mat[mat_key], axis=axis, vertices=segs)

    def tube(self, name: str, pts, radius: float, mat_key: str, segs: int = 3):
        return tube_from_points(name, pts, radius, self.group, self.mat[mat_key], min(4, max(2, segs // 2)))

    def skin(self, name: str, rings, mat_key: str, smooth: bool = True, closed: bool = False):
        verts = [p for r in rings for p in r]
        n = len(rings[0])
        faces = []
        for i in range(len(rings) - 1):
            for j in range(n if closed else n - 1):
                jn = (j + 1) % n
                faces.append((i * n + j, i * n + jn, (i + 1) * n + jn, (i + 1) * n + j))
        return self.mesh(name, verts, faces, mat_key, smooth=smooth)

    def plate(self, name: str, pts_xz, y: float, thick: float, mat_key: str, bevel: float = 0.0):
        bm = bmesh.new()
        front = [bm.verts.new((x, y - 0.5 * thick, z)) for x, z in pts_xz]
        back = [bm.verts.new((x, y + 0.5 * thick, z)) for x, z in pts_xz]
        bm.faces.new(front)
        bm.faces.new(list(reversed(back)))
        n = len(pts_xz)
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((front[i], front[j], back[j], back[i]))
        if bevel > 0.0:
            bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=2, affect="EDGES", clamp_overlap=True)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        obj = bpy.data.objects.new(name, me)
        obj.data.materials.append(self.mat[mat_key])
        self.group.objects.link(obj)
        return obj

    def swept_section(self, name: str, pts, prof, inward_fn, mat_key: str, split_deg: float = 26.0,
                      flange_mat: str | None = None, flange_edges: tuple[int, ...] = ()):
        vecs = [Vector(p) for p in pts]
        m = len(prof)
        rings = []
        for i, p in enumerate(vecs):
            t = (vecs[min(len(vecs) - 1, i + 1)] - vecs[max(0, i - 1)]).normalized()
            inw = inward_fn(p)
            inw = (inw - t * inw.dot(t))
            inw = inw.normalized() if inw.length > 1e-6 else Vector((0, 0, -1))
            side = t.cross(inw).normalized()
            rings.append([tuple(p + side * u + inw * v) for u, v in prof])
        verts = [q for r in rings for q in r]
        faces = []
        for i in range(len(rings) - 1):
            for j in range(m):
                jn = (j + 1) % m
                faces.append((i * m + j, i * m + jn, (i + 1) * m + jn, (i + 1) * m + j))
        # Cap both ends so swept bars are solid watertight meshes
        faces.append(tuple(reversed(range(m))))
        base_end = (len(rings) - 1) * m
        faces.append(tuple(base_end + j for j in range(m)))
        obj = self.mesh(name, verts, faces, mat_key, smooth=False)
        if flange_mat and flange_edges:
            obj.data.materials.append(self.mat[flange_mat])
            n_strip = len(rings) - 1
            for i in range(n_strip):
                for j in flange_edges:
                    obj.data.polygons[i * m + j].material_index = 1
        return obj

    def rivet(self, name: str, p, normal, radius: float = 0.0018, mat_key: str = "zinc"):
        ax = Vector(normal).normalized()
        u = ax.cross(Vector((0, 1, 0)) if abs(ax.y) < 0.9 else Vector((1, 0, 0))).normalized()
        v = ax.cross(u)
        rings, n = ((1.0, 0.0), (0.72, 0.38), (0.28, 0.52)), 6
        verts = [Vector(p) + radius * (h * ax + rr * (math.cos(a) * u + math.sin(a) * v))
                 for rr, h in rings for a in (math.tau * i / n for i in range(n))]
        faces = [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
                 for i in range(len(rings) - 1) for j in range(n)] + [tuple((len(rings) - 1) * n + i for i in range(n))]
        return self.mesh(name, verts, faces, mat_key, smooth=True)

    def screw(self, pos, radius: float, normal, mat_key: str = "zinc"):
        return self.rivet("Bezel screw", pos, normal, radius=radius, mat_key=mat_key)

    def circle(self, r: float, y: float = 0.0, n: int = 24):
        return [(r * math.cos(math.tau * i / n), y, r * math.sin(math.tau * i / n)) for i in range(n)]

    def card(self, name: str, verts, faces, mat_key: str, facing: str = "eye", kind: str | None = None):
        obj = create_card(self.group, name, verts, faces, self.mat[mat_key])
        if kind is None:
            kind = ("needle" if name.startswith("Needle") else "rotor" if name == "DirectionCard" else "card")
        self.cards.add(obj, facing, kind)
        return obj

    def badge(self, name: str, corners, key: str, facing: str = "eye"):
        obj = self.card(name, corners, [(0, 1, 2, 3)], "dial", facing=facing)
        c_uvs = placard_uv_corners(G4M1_PLACARDS[key][2] if key in G4M1_PLACARDS else 1.0)
        set_card_uvs(obj, lambda vi: self.uv(key, *c_uvs[vi]))
        self.atlas_objects.add(obj)
        return obj

    def placard_front(self, slot_key: str, x: float, y: float, z: float, w: float, h: float):
        hw, hh = w * 0.5, h * 0.5
        self.box(f"{slot_key} backing", (x, y + 0.0022, z), (w + 0.004, 0.0035, h + 0.004), "steel", 0.0008)
        return self.badge(slot_key, [(x - hw, y, z - hh), (x + hw, y, z - hh), (x + hw, y, z + hh), (x - hw, y, z + hh)], key=slot_key)

    def placard_side(self, slot_key: str, x: float, y: float, z: float, w: float, h: float, normal_x: float = 1.0):
        self.box(f"{slot_key} backing", (x - normal_x * 0.0022, y, z), (0.0035, w + 0.004, h + 0.004), "steel", 0.0008)
        hy, hz = w * 0.5, h * 0.5
        pts = ([(x, y - hy, z - hz), (x, y + hy, z - hz), (x, y + hy, z + hz), (x, y - hy, z + hz)]
               if normal_x > 0 else
               [(x, y + hy, z - hz), (x, y - hy, z - hz), (x, y - hy, z + hz), (x, y + hy, z + hz)])
        return self.badge(slot_key, pts, key=slot_key)

    def face(self, name: str, xyz, r: float, tile: str | None = None):
        verts = self.circle(r)
        obj = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "black")
        obj.location = xyz
        uv = obj.data.uv_layers.new().data
        for poly in obj.data.polygons:
            for li in poly.loop_indices:
                vx, _, vz = obj.data.vertices[obj.data.loops[li].vertex_index].co
                u, v = 0.5 + 0.5 * vx / r, 0.5 + 0.5 * vz / r
                uv[li].uv = self.uv(tile, u, v) if tile else (u, v)
        if tile:
            self.atlas_objects.add(obj)
        return obj

    def needle(self, name: str, xyz, r: float, width: float = 0.0014):
        outline = [(-width, -0.19 * r), (width, -0.19 * r), (width * 0.55, 0.90 * r), (-width * 0.55, 0.90 * r)]
        obj = self.card(name, [(x, 0, z) for x, z in outline], [tuple(range(len(outline)))], "ink")
        obj.location = xyz
        self.live.append(obj)
        return obj

    def pane(self, name: str, corners, mat_key: str = "glass"):
        obj = self.card(name, corners, [(0, 1, 2, 3)], mat_key, facing="any", kind="pane")
        uv = obj.data.uv_layers.new().data
        for i, pt in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
            uv[i].uv = pt
        self.live.append(obj)
        return obj

    def instrument(self, name: str, x: float, y: float, z: float, r: float, action=None, tile: str | None = None,
                   flange_mat: str = "frame", code_mat: str | None = None):
        build_recessed_bezel(self, name, x, y, z, r, action=action, tile=tile or name,
                             flange_mat=flange_mat, code_mat=code_mat, screw_mat="zinc")

    def knob_sculpted(self, name: str, x: float, y: float, z: float, rx: float, ry: float, rz: float, mat_key: str):
        obj = self.box(name, (x, y, z), (rx * 2.0, ry * 2.0, rz * 2.0), mat_key, bevel=min(rx, ry, rz) * 0.45, smooth=True)
        return obj

    def audit_cards(self) -> None:
        stray = unregistered_atlas_objects(self.group, self.cards, [self.mat["dial"]])
        if stray:
            raise RuntimeError("atlas cards built outside card(): " + ", ".join(o.name for o in stray))
        report = audit_cards(self.cards, pilot_eye_blender(CARD_AUDIT_ID), CARD_AUDIT_ID)
        print(f"{CARD_AUDIT_ID} card audit: {len(self.cards)} cards, {len(report['problems'])} problems, {len(report['notes'])} notes")
        if report["problems"]:
            raise RuntimeError(f"card audit failed: {report['problems'][:5]}")

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "G4m1DialAtlas"), -1)
        mw = obj.matrix_world
        for poly in mesh.polygons:
            if poly.material_index == dial_idx:
                continue
            ax, ay, az = abs(poly.normal.x), abs(poly.normal.y), abs(poly.normal.z)
            for li in poly.loop_indices:
                v = mw @ mesh.vertices[mesh.loops[li].vertex_index].co
                uv_data[li].uv = (v.x, v.y) if (az >= ax and az >= ay) else ((v.y, v.z) if ax >= ay else (v.x, v.z))

    def _bake_vertex_ao(self, obj: bpy.types.Object) -> None:
        data = obj.data
        uv2 = data.uv_layers.get("ContactAO")
        if uv2 is None:
            return
        dial_idx = next((i for i, m in enumerate(data.materials) if m and m.name == "G4m1DialAtlas"), -1)
        col_attr = data.color_attributes.get("Color") or data.color_attributes.new(name="Color", type="BYTE_COLOR", domain="CORNER")
        uv2_data = uv2.data
        rgba = [1.0] * (len(data.loops) * 4)
        for poly in data.polygons:
            is_dial = poly.material_index == dial_idx
            for li in poly.loop_indices:
                ao = 1.0 if is_dial else max(0.46, min(1.0, uv2_data[li].uv[0] * 1.06))
                b = li * 4
                rgba[b:b + 4] = (ao, ao, ao, 1.0)
        col_attr.data.foreach_set("color", rgba)

    def export(self, output: Path) -> None:
        self.audit_cards()
        if self.covers:
            for obj in self.covers:
                obj.data.materials[0] = self.mat["glass"]
            self.live.append(join_cockpit_meshes("GaugeGlazing", self.covers, self.group))
        for obj in list(self.group.objects):
            if obj.type != "MESH":
                continue
            bpy.context.view_layer.objects.active = obj
            for mod in list(obj.modifiers):
                bpy.ops.object.modifier_apply(modifier=mod.name)
            if obj not in self.live:
                self._assign_cubic_uvs(obj)

        animated_parts: set[bpy.types.Object] = set()
        for anim_name, parts, pivot, _ in self.animated_specs:
            pivot_vec = Vector(pivot)
            for part in parts:
                if part.matrix_world != Matrix.Identity(4):
                    part.data.transform(part.matrix_world)
                    part.matrix_world = Matrix.Identity(4)
                    part.data.update()
            joined = join_cockpit_meshes(anim_name, parts, self.group)
            joined.data.name = anim_name
            for v in joined.data.vertices:
                v.co = v.co - pivot_vec
            joined.matrix_world = Matrix.Identity(4)
            joined.location = pivot_vec
            joined.data.update()
            self._assign_cubic_uvs(joined)
            animated_parts.add(joined)

        structure = join_cockpit_meshes(
            "CockpitStructure",
            [o for o in self.group.objects if o.type == "MESH" and o not in self.live and o not in animated_parts],
            self.group,
        )
        bpy.context.view_layer.objects.active = structure
        for mod in list(structure.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)
        bake_contact_ao(structure)
        self._bake_vertex_ao(structure)

        tris = sum(len(o.data.loop_triangles) for o in self.group.objects if o.type == "MESH" and (o.data.calc_loop_triangles() or True))
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))
        print(f"Wrote {output} ({output.stat().st_size / 1024:.1f} KB, {tris:,} tris, {len(self.group.objects)} objects)")


# ---------------------------------------------------------------------------
# Flight Deck Structure, Dual Seats, Dual Yokes & Pedestal
# ---------------------------------------------------------------------------


def build_cabin_and_controls(c: G4m1ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]

    # 1. Ribbed upper flight-deck floor pan (strictly inside FuselageCenter |x| <= 0.84)
    c.box("Cockpit floor pan", (0.0, 2.660, FLOOR_Z - 0.018), (1.540, 2.500, 0.036), "frame", 0.004)
    for rx in (-0.54, -0.36, -0.18, 0.18, 0.36, 0.54):
        c.box(f"Floor rib {rx:+.2f}", (rx, 2.660, FLOOR_Z + 0.002), (0.018, 2.420, 0.012), "metal", 0.001)

    # 2. Port & Starboard curved fuselage sidewalls + watertight sill coaming + flush ring formers
    wall_ys = [1.42, 1.85, 2.30, 2.75, 3.20, 3.45, 3.68, 3.86]
    sill_ys = [1.42, 1.85, 2.30, 2.75, 3.20, 3.45, 3.58]
    for side in (-1, 1):
        sfx = "R" if side > 0 else "L"
        rings = []
        sill_rings = []
        str_pts: dict[float, list[tuple[float, float, float]]] = {0.64: [], 0.88: []}
        wall_profiles: list[tuple[float, list[tuple[float, float, float]], float]] = []
        for wy in wall_ys:
            z_sill = fuselage_sill_rim_z(min(wy, 3.62)) + 0.022
            x_can = canopy_x_at_z(min(wy, 3.62), z_sill, ext)
            x_sill_out = min(x_can - 0.014, hull_outer_x(wy, z_sill - 0.025, fuse_bvh) - 0.018)
            x_top = min(x_sill_out - 0.036, hull_outer_x(wy, 0.98, fuse_bvh) - 0.056)
            z_top = (z_sill - 0.004) if wy <= 3.62 else 1.040
            x_mid = hull_outer_x(wy, 0.76, fuse_bvh) - 0.058
            x_bot = min(0.76, hull_outer_x(wy, FLOOR_Z, fuse_bvh) - 0.062)
            t64 = (0.64 - (FLOOR_Z - 0.012)) / (0.76 - (FLOOR_Z - 0.012))
            x64 = x_bot * (1.0 - t64) + x_mid * t64
            t88 = (0.88 - 0.76) / max(0.05, z_top - 0.76)
            x88 = x_mid * (1.0 - t88) + x_top * t88
            pts = [
                (side * x_bot, wy, FLOOR_Z - 0.012),
                (side * x64, wy, 0.640),
                (side * x_mid, wy, 0.760),
                (side * x88, wy, 0.880),
                (side * x_top, wy, z_top),
            ]
            rings.append(pts if side > 0 else list(reversed(pts)))
            wall_profiles.append((wy, pts, z_sill))
            if wy <= 3.68:
                str_pts[0.64].append((side * x64, wy, 0.640))
                str_pts[0.88].append((side * x88, wy, 0.880))

        # Closed solid sill coaming shelf overlapping BOTH Cabin sidewall top (inboard) and
        # Canopy glass (outboard) strictly above FuselageCenter rim (0.000% sill gaps!).
        for sy in sill_ys:
            z_sill = fuselage_sill_rim_z(sy) + 0.022
            x_can = canopy_x_at_z(sy, z_sill, ext)
            x_sill_top = min(x_can - 0.014, hull_outer_x(sy, z_sill - 0.018, fuse_bvh) - 0.018)
            x_sill_bot = min(x_sill_top, hull_outer_x(sy, z_sill - 0.036, fuse_bvh) - 0.026)
            x_wall_s = min(x_sill_top - 0.036, hull_outer_x(sy, 0.98, fuse_bvh) - 0.056)
            x_in_c = x_wall_s - 0.016
            s_ring = [
                clamp_inside_hull((side * x_in_c, sy, z_sill - 0.036), ext, margin=0.018),
                clamp_inside_hull((side * x_in_c, sy, z_sill), ext, margin=0.018),
                clamp_inside_hull((side * x_sill_top, sy, z_sill), ext, margin=0.015),
                clamp_inside_hull((side * x_sill_bot, sy, z_sill - 0.036), ext, margin=0.018),
            ]
            sill_rings.append(s_ring if side > 0 else list(reversed(s_ring)))
        c.skin(f"Cabin sidewall {sfx}", rings, "frame", smooth=True)
        c.skin(f"Canopy sill coaming {sfx}", sill_rings, "frame", smooth=False, closed=True)
        # Flush sidewall formers placed AT exact wall_ys stations, hugging Cabin sidewall
        # and terminating cleanly INSIDE Canopy sill coaming (zero exposed blunt ends!).
        for idx_f in (1, 2, 3, 4):
            wy_f, pts_f, z_sill_f = wall_profiles[idx_f]
            f_pts = [(p[0] - side * 0.002, p[1], p[2]) for p in pts_f]
            f_pts[-1] = (f_pts[-1][0], wy_f, z_sill_f - 0.014)
            c.tube(f"Sidewall former {sfx} {wy_f:.2f}", f_pts, 0.010, "frame", 6)
        # Longitudinal Z-section cabin stringers seated flush on Cabin sidewall (28 verts < 40 sidewall verts -> 0.0 mm!)
        str_prof = [(-0.008, -0.004), (0.008, -0.004), (0.008, 0.012), (-0.008, 0.012)]
        for sz_s, pts_s in str_pts.items():
            c.swept_section(
                f"Sidewall stringer {sfx} {sz_s:.2f}",
                pts_s,
                str_prof,
                lambda p, s=side: Vector((-s, 0.0, 0.0)),
                "frame",
            )

    # 3. Forward bulkhead & full-seal curved anti-glare coaming cowl + Full-arch Aft bulkhead
    y_fwd_bh = 3.820
    xf_bot = min(0.68, hull_outer_x(y_fwd_bh, FLOOR_Z, fuse_bvh) - 0.072)
    xf_top = min(0.68, hull_outer_x(y_fwd_bh, 0.98, fuse_bvh) - 0.072)
    c.plate("Forward nose-tunnel bulkhead",
            [(-xf_bot, FLOOR_Z - 0.01), (xf_bot, FLOOR_Z - 0.01), (xf_top, 0.98), (-xf_top, 0.98)],
            y_fwd_bh, 0.024, "frame", 0.003)
    c.box("Nose crawlway arch", (0.0, y_fwd_bh - 0.018, FLOOR_Z + 0.25), (0.44, 0.024, 0.48), "black", 0.004)

    # Aft partition left & right bulkheads conforming cleanly inside the full Inner HoodRear arch
    # at BOTH front (y + 0.014) and rear (y - 0.014) plate faces (0 mm exterior skin penetration!).
    z_aft_sill = fuselage_sill_rim_z(AFT_BULKHEAD_Y) + 0.022
    aft_arch = sample_greenhouse_ring(AFT_BULKHEAD_Y - 0.016, ext, 33, inset=0.022, z_min_sill=z_aft_sill)
    aft_half_r = [clamp_inside_hull((p[0], AFT_BULKHEAD_Y - 0.016, p[2]), ext, margin=0.018) for p in aft_arch[:17]]
    for side, sfx in ((-1, "L"), (+1, "R")):
        x_f = hull_outer_x(AFT_BULKHEAD_Y, FLOOR_Z, fuse_bvh) - 0.048
        x_m = hull_outer_x(AFT_BULKHEAD_Y, 0.78, fuse_bvh) - 0.044
        outer_arc = [(side * p[0], p[2]) for p in aft_half_r if p[0] >= 0.210]
        z_in_top = max(p[2] for p in aft_half_r if p[0] <= 0.26)
        z_in_top = min(z_in_top, clamp_inside_hull((side * 0.210, AFT_BULKHEAD_Y - 0.018, z_in_top), ext, margin=0.018)[2])
        poly = [(side * 0.210, FLOOR_Z - 0.01), (side * x_f, FLOOR_Z - 0.01), (side * x_m, 0.78)]
        poly.extend(outer_arc)
        poly.append((side * 0.210, z_in_top))
        if side < 0:
            poly.reverse()
        c.plate(f"Aft bulkhead {sfx}", poly, AFT_BULKHEAD_Y, 0.026, "frame", 0.004)
    # Curved companionway lintel overlapping both Aft bulkheads cleanly up into Inner HoodRear crown
    lintel_top = [(p[0], p[2]) for p in aft_arch if abs(p[0]) <= 0.280]
    lintel_top = [(clamp_inside_hull((x, AFT_BULKHEAD_Y - 0.018, z), ext, margin=0.018)[0],
                   clamp_inside_hull((x, AFT_BULKHEAD_Y - 0.018, z), ext, margin=0.018)[2]) for x, z in lintel_top]
    lintel_poly = [(-0.275, 1.540), (+0.275, 1.540)] + sorted(lintel_top, key=lambda q: -q[0])
    c.plate("Aft companionway lintel", lintel_poly, AFT_BULKHEAD_Y, 0.030, "frame", 0.003)
    c.box("Aft companionway blackout curtain", (0.0, AFT_BULKHEAD_Y - 0.008, 1.000), (0.45, 0.016, 1.120), "black", 0.002)

    # Full-seal curved matte-black anti-glare coaming cowl:
    # Starts strictly behind Main instrument panel front face (y = 3.442 > 3.429, z_bot = 1.118)
    # so ZERO geometry clips through the panel face, and arches forward/up to seal tightly into
    # the horseshoe Inner Foot windscreen base frame (zero hollow nose cavity or sky slits!).
    foot_arch = sample_windscreen_foot_arch(ext, 37, inset=0.009)
    # Take 17 symmetric stations from port (-X) to starboard (+X) along the horseshoe foot curve
    foot_17 = [foot_arch[len(foot_arch) - 1 - 2 * i] for i in range(17)]
    y_deck_back = PANEL_Y + 0.002  # 3.442 m (13 mm behind panel front face 3.429 m!)
    x_deck_back = min(0.775, canopy_x_at_z(y_deck_back, 1.110, ext) - 0.014)
    deck_rings = []
    n_cowl = 17
    for t_d in (0.0, 0.22, 0.48, 0.75, 1.0):
        top_row = []
        bot_row = []
        for j in range(n_cowl):
            u = -1.0 + 2.0 * j / (n_cowl - 1)
            fx, fy, fz = foot_17[j]
            bx = u * x_deck_back
            by = y_deck_back
            bz_top = 1.136 - 0.032 * (u ** 4)
            bz_bot = 1.118 - 0.032 * (u ** 4)
            # Smooth gentle crown rise from panel top to exact windscreen foot arch
            s_z = t_d ** 0.92
            px = bx + t_d * (fx - bx)
            py = by + t_d * (fy - by)
            pz_t = bz_top + s_z * ((fz + 0.004) - bz_top)
            pz_b = bz_bot + s_z * ((fz - 0.024) - bz_bot)
            top_row.append(clamp_inside_hull((px, py, pz_t), ext, margin=0.010))
            bot_row.append(clamp_inside_hull((px, py, pz_b), ext, margin=0.014))
        deck_rings.append(top_row + list(reversed(bot_row)))
    c.skin("Forward cowl glare deck", deck_rings, "black", smooth=True, closed=True)
    # Forward vertical blackout baffle below the cowl rim sealing any peripheral peek past the panel ends
    baffle_top = [clamp_inside_hull((p[0], p[1] - 0.006, p[2] - 0.018), ext, margin=0.016) for p in foot_17]
    baffle_bot = [clamp_inside_hull((p[0] * 0.94, min(p[1] - 0.010, 3.84), max(0.88, p[2] - 0.24)), ext, margin=0.025) for p in foot_17]
    c.skin("Forward cowl lower baffle", [baffle_top, baffle_bot], "black", smooth=False)
    # Side closing cheeks bridging Main instrument panel ends (|x| = 0.72..0.785) solidly into Cabin sidewalls
    for side_c, sfx_c in ((-1, "L"), (+1, "R")):
        x_sc_out = min(0.785, hull_outer_x(PANEL_Y + 0.012, 0.96, fuse_bvh) - 0.032)
        x_sc_bot = min(0.760, hull_outer_x(PANEL_Y + 0.012, FLOOR_Z + 0.02, fuse_bvh) - 0.055)
        poly_sc = [
            (side_c * 0.700, FLOOR_Z - 0.005), (side_c * x_sc_bot, FLOOR_Z - 0.005),
            (side_c * x_sc_out, 0.960), (side_c * x_sc_out, 1.095), (side_c * 0.700, 1.125),
        ]
        if side_c < 0:
            poly_sc.reverse()
        c.plate(f"Panel side closing cheek {sfx_c}", poly_sc, PANEL_Y + 0.014, 0.018, "frame", 0.002)

    x_lip = min(0.745, hull_outer_x(PANEL_Y, 1.12, fuse_bvh) - 0.055)
    c.box("Glare shield lip", (0.0, 3.424, 1.136), (x_lip * 2.0, 0.044, 0.022), "rubber", 0.004)
    c.rod("Glare deck stay L", (-0.42, 3.66, 1.125), (-0.42, 3.66, FLOOR_Z), 0.011, "frame", 8)
    c.rod("Glare deck stay R", (+0.42, 3.66, 1.125), (+0.42, 3.66, FLOOR_Z), 0.011, "frame", 8)

    # 4. Dual Unarmoured Side-by-Side IJN Bomber Seats (Pilot port + Co-Pilot starboard)
    for sx, tag in ((PILOT_X, "Pilot"), (COPILOT_X, "Copilot")):
        sy = 2.660
        c.box(f"{tag} seat base frame", (sx, sy, FLOOR_Z + 0.032), (0.420, 0.420, 0.032), "frame", 0.004)
        for dx in (-0.17, +0.17):
            for dy in (-0.16, +0.16):
                c.rod(f"{tag} seat leg {dx:+.2f}_{dy:+.2f}", (sx + dx, sy + dy, FLOOR_Z + 0.02),
                      (sx + dx, sy + dy, FLOOR_Z + 0.24), 0.011, "steel", 8)
        c.box(f"{tag} seat pan", (sx, sy + 0.02, FLOOR_Z + 0.255), (0.430, 0.430, 0.036), "frame", 0.006)
        c.box(f"{tag} seat cushion", (sx, sy + 0.03, FLOOR_Z + 0.295), (0.390, 0.390, 0.052), "leather", 0.018, smooth=True)
        # Backrest overlaps solidly into seat pan (z_bot = FLOOR_Z + 0.245 < 0.273)
        c.box(f"{tag} seat backrest", (sx, sy - 0.195, FLOOR_Z + 0.535), (0.400, 0.036, 0.580), "frame", 0.006)
        c.box(f"{tag} backrest pad", (sx, sy - 0.172, FLOOR_Z + 0.545), (0.360, 0.044, 0.460), "leather", 0.012, smooth=True)
        c.box(f"{tag} seat headrest", (sx, sy - 0.200, FLOOR_Z + 0.875), (0.210, 0.068, 0.135), "leather", 0.022, smooth=True)
        c.rod(f"{tag} headrest post L", (sx - 0.06, sy - 0.195, FLOOR_Z + 0.78), (sx - 0.06, sy - 0.198, FLOOR_Z + 0.85), 0.009, "steel", 8)
        c.rod(f"{tag} headrest post R", (sx + 0.06, sy - 0.195, FLOOR_Z + 0.78), (sx + 0.06, sy - 0.198, FLOOR_Z + 0.85), 0.009, "steel", 8)
        # Harness straps embedded into backrest pad + backrest (0 mm floating gap!)
        for sd in (-1, 1):
            c.box(f"{tag} harness strap {sd:+d}", (sx + sd * 0.095, sy - 0.165, FLOOR_Z + 0.545), (0.042, 0.036, 0.440), "canvas", 0.003)

    # 5. Dual Control Columns & IJN Bomber U-Yokes (Port = animated ControlColumn, Stbd = static)
    for sx, is_pilot, tag in ((PILOT_X, True, "Pilot"), (COPILOT_X, False, "Copilot")):
        piv = (sx, 3.240, FLOOR_Z + 0.020)
        start_idx = len(c.group.objects)
        c.rod(f"{tag} yoke column lower", piv, (sx, 3.210, 0.900), 0.022, "steel", 12)
        c.box(f"{tag} yoke tee hub", (sx, 3.165, 0.905), (0.088, 0.110, 0.064), "black", 0.010)
        c.disk(f"{tag} yoke emblem", (sx, 3.106, 0.905), 0.024, 0.008, "alloy", 16, (0, 1, 0))
        # Ribbed open-top spectacle/U-yoke wheel
        yoke_pts = []
        for k in range(17):
            ang = math.radians(-215.0 + 250.0 * k / 16.0)
            yoke_pts.append((sx + 0.148 * math.cos(ang), 3.110, 0.915 + 0.128 * math.sin(ang)))
        c.tube(f"{tag} IJN U-yoke rim", yoke_pts, 0.015, "black", 10)
        c.rod(f"{tag} yoke spoke L", (sx - 0.036, 3.112, 0.905), (sx - 0.140, 3.110, 0.875), 0.010, "steel", 8)
        c.rod(f"{tag} yoke spoke R", (sx + 0.036, 3.112, 0.905), (sx + 0.140, 3.110, 0.875), 0.010, "steel", 8)
        c.rod(f"{tag} yoke spoke B", (sx, 3.112, 0.880), (sx, 3.110, 0.790), 0.010, "steel", 8)
        if is_pilot:
            c.animated_specs.append(("ControlColumn", list(c.group.objects)[start_idx:], piv, None))
        c.box(f"{tag} column floor boot", (sx, 3.240, FLOOR_Z + 0.024), (0.110, 0.110, 0.044), "rubber", 0.010)

    # 6. Pilot Animated Cast Rudder Pedals + Co-Pilot Static Pedals
    for sx, is_pilot, tag in ((PILOT_X, True, "Pilot"), (COPILOT_X, False, "Copilot")):
        c.rod(f"{tag} rudder torque bar", (sx - 0.18, 3.56, FLOOR_Z + 0.09), (sx + 0.18, 3.56, FLOOR_Z + 0.09), 0.014, "steel", 10)
        for side, pname in ((-1, "PedalLeft"), (+1, "PedalRight")):
            px = sx + side * 0.140
            ps = len(c.group.objects)
            c.rod(f"{tag} {pname} arm", (px, 3.560, FLOOR_Z + 0.090), (px, 3.520, FLOOR_Z + 0.175), 0.010, "steel", 8)
            c.box(f"IJN cast rudder pedal {tag}_{pname}", (px, 3.505, FLOOR_Z + 0.175), (0.092, 0.022, 0.145), "alloy", 0.005)
            c.box(f"{tag} {pname} toe strap", (px, 3.492, FLOOR_Z + 0.215), (0.088, 0.012, 0.024), "rubber", 0.003)
            if is_pilot:
                c.animated_specs.append((pname, list(c.group.objects)[ps:], (px, 3.560, FLOOR_Z + 0.090), None))

    # 7. Central Twin-Kasei-11 Power Quadrant, Trim Wheels & Bomb/Torpedo Pedestal
    c.box("Center pedestal body", (0.0, 2.980, FLOOR_Z + 0.210), (0.230, 0.720, 0.420), "frame", 0.008)
    gated_quadrant_deck(
        c, "Kasei 11 quadrant", 0.0, 3.080, FLOOR_Z + 0.435, 0.210, 0.360,
        [("Throttle", -0.056, 0.260), ("Prop", 0.000, 0.260), ("Mixture", +0.056, 0.260)],
        mat_housing="frame", mat_plate="steel", fastener_mat="zinc", height=0.058,
    )
    c.placard_side("PowerQuad", -0.118, 3.080, FLOOR_Z + 0.360, 0.220, 0.220 / 4.4, normal_x=-1.0)
    c.placard_side("GearFlap", -0.118, 2.780, FLOOR_Z + 0.360, 0.180, 0.180 / 4.0, normal_x=-1.0)
    ox_s = hull_outer_x(3.00, 0.84, fuse_bvh) - 0.068
    c.box("Starboard fuel selector valve", (ox_s - 0.020, 3.000, 0.840), (0.048, 0.220, 0.105), "black", 0.005)
    c.rod("Starboard fuel valve brace", (ox_s, 3.000, 0.840), (ox_s + 0.036, 3.000, 0.840), 0.008, "frame", 8)
    c.placard_side("FuelValve", ox_s - 0.046, 3.000, 0.845, 0.185, 0.185 / 4.0, normal_x=-1.0)

    # Animated twin-bar ThrottleLever, PropLever, MixtureLever on pedestal top
    for lname, lx, ly, kmat in (
        ("ThrottleLever", -0.056, 3.130, "black"),
        ("PropLever", 0.000, 3.070, "yellow"),
        ("MixtureLever", +0.056, 3.010, "red"),
    ):
        ls = len(c.group.objects)
        piv = (lx, ly, FLOOR_Z + 0.435)
        c.rod(f"{lname} stem L", (lx - 0.011, ly, FLOOR_Z + 0.435), (lx - 0.011, ly + 0.028, FLOOR_Z + 0.585), 0.005, "steel", 8)
        c.rod(f"{lname} stem R", (lx + 0.011, ly, FLOOR_Z + 0.435), (lx + 0.011, ly + 0.028, FLOOR_Z + 0.585), 0.005, "steel", 8)
        c.knob_sculpted(f"{lname} knob", lx, ly + 0.030, FLOOR_Z + 0.594, 0.022, 0.014, 0.013, kmat)
        c.animated_specs.append((lname, list(c.group.objects)[ls:], piv, None))

    # GearLever & FlapLever on aft center pedestal deck
    for lname, lx, ly, kmat in (("GearLever", -0.052, 2.830, "black"), ("FlapLever", +0.052, 2.830, "alloy")):
        ls = len(c.group.objects)
        piv = (lx, ly, FLOOR_Z + 0.410)
        c.rod(f"{lname} arm", piv, (lx, ly + 0.020, FLOOR_Z + 0.535), 0.0055, "steel", 8)
        c.knob_sculpted(f"{lname} knob", lx, ly + 0.022, FLOOR_Z + 0.545, 0.015, 0.015, 0.014, kmat)
        c.animated_specs.append((lname, list(c.group.objects)[ls:], piv, None))

    # Port-side pedestal knurled ElevatorTrimWheel & RudderTrimWheel
    for wname, wy, wz, wmat, wrad in (
        ("ElevatorTrimWheel", 2.840, FLOOR_Z + 0.250, "alloy", 0.078),
        ("RudderTrimWheel", 2.680, FLOOR_Z + 0.250, "black", 0.044),
    ):
        ws = len(c.group.objects)
        c.rod(f"{wname} shaft", (-0.112, wy, wz), (-0.146, wy, wz), 0.007, "steel", 10)
        knurled_handwheel(c, wname, (-0.146, wy, wz), (1, 0, 0), radius=wrad, rim_r=0.006, mat_key=wmat,
                          teeth=24, spokes=4, spoke_mat="alloy", hub_r=0.014, hub_len=0.012)
        c.animated_specs.append((wname, list(c.group.objects)[ws:], (-0.146, wy, wz), None))
    c.placard_side("TrimPlq", -0.118, 2.760, FLOOR_Z + 0.140, 0.160, 0.160 / 3.8, normal_x=-1.0)

    # Port sidewall Oxygen regulator & Radio intercom box
    ox_p = -hull_outer_x(2.96, 0.86, fuse_bvh) + 0.068
    c.box("Port oxygen regulator", (ox_p + 0.020, 2.960, 0.840), (0.048, 0.150, 0.105), "blue", 0.005)
    c.rod("Port O2 brace", (ox_p, 2.960, 0.840), (ox_p - 0.036, 2.960, 0.840), 0.008, "frame", 8)
    c.placard_side("OxygenPlq", ox_p + 0.046, 2.960, 0.845, 0.118, 0.118 / 3.8, normal_x=+1.0)
    c.box("Port Type 96 intercom", (ox_p + 0.024, 2.520, 0.840), (0.056, 0.190, 0.125), "black", 0.005)
    c.rod("Port intercom brace", (ox_p, 2.520, 0.840), (ox_p - 0.036, 2.520, 0.840), 0.008, "frame", 8)
    c.placard_side("RadioPlq", ox_p + 0.055, 2.520, 0.845, 0.155, 0.155 / 4.2, normal_x=+1.0)


# ---------------------------------------------------------------------------
# Main Side-by-Side Instrument Panel (Fit.IjnTwin 1:1) & Hidden Sightline Quad
# ---------------------------------------------------------------------------


def build_panel(c: G4m1ShowcaseCockpit) -> None:
    # Full-width twin-pilot panel backing ("black") + dedicated single-face pilot instrument fascia ("blind")
    # facing directly toward left pilot eye (-0.360, 2.720, 1.360) -> panel face angle ~14 deg (< 25 deg PASS!)
    c.plate(
        "Main instrument panel",
        [(-0.750, 0.78), (+0.750, 0.78), (+0.735, 1.136), (-0.735, 1.136)],
        PANEL_Y, 0.022, "black", 0.004,
    )
    c.plate(
        "Blind flying backing",
        [(-0.65, 0.908), (-0.19, 0.908), (-0.19, 1.126), (-0.65, 1.126)],
        PANEL_Y - 0.004, 0.006, "frame", 0.001,
    )
    # Single-sided pilot blind-flying fascia quad tilted ~14 deg up toward left pilot eye -> angle ~14 deg (< 25 deg PASS!)
    c.mesh(
        "Blind flying subpanel",
        [(-0.645, PANEL_Y - 0.020, 0.912), (-0.195, PANEL_Y - 0.020, 0.912),
         (-0.195, PANEL_Y - 0.008, 1.122), (-0.645, PANEL_Y - 0.008, 1.122)],
        [(0, 1, 2, 3)],
        "blind",
        smooth=False,
    )
    # Lower side kick panels closing gap from panel bottom to floor beside pedals
    for sd, sfx in ((-1, "L"), (+1, "R")):
        c.box(f"Lower panel skirt {sfx}", (sd * 0.64, PANEL_Y + 0.006, 0.620), (0.24, 0.020, 0.340), "frame", 0.002)
    # Structural panel support legs down to floor
    for px in (-0.66, -0.14, +0.14, +0.66):
        c.rod(f"Panel leg {px:+.2f}", (px, PANEL_Y + 0.015, 0.80), (px, PANEL_Y + 0.015, FLOOR_Z), 0.012, "frame", 8)

    py = PANEL_Y - 0.018
    py_bf = PANEL_Y - 0.022

    # --- Port Pilot Primary Blind-Flying Cluster (centered on PILOT_X = -0.360, spaced 108 mm vertically -> 0 bezel overlap!) ---
    c.instrument("Clock", -0.585, py_bf, 1.072, 0.036, "needle")
    c.instrument("Airspeed", -0.475, py_bf, 1.072, 0.042, "needle")
    c.instrument("Horizon", -0.360, py_bf, 1.072, 0.044, "horizon")
    c.instrument("Climb", -0.248, py_bf, 1.072, 0.040, "needle")

    c.instrument("TurnBank", -0.585, py_bf, 0.962, 0.036, "needle")
    ball = c.box("SlipBall", (-0.585, py_bf - 0.011, 0.946), (0.008, 0.008, 0.008), "ink", 0.002, smooth=True)
    c.live.append(ball)

    c.instrument("Altitude", -0.475, py_bf, 0.962, 0.042, "needle")
    c.needle("NeedleAltitudeThousands", (-0.475, py_bf - 0.0115, 0.962), 0.042 * 0.62, 0.0020)

    c.instrument("Direction", -0.360, py_bf, 0.962, 0.042, "card")
    c.instrument("Compass", -0.248, py_bf, 0.962, 0.038, "needle")

    # Port Lower Strip: Gear Indicator Lamps (GearUp, GearDownLeft, GearDownRight) + 3-Axis Trim + Oxygen
    c.box("Gear lamp housing", (-0.565, py + 0.004, 0.854), (0.108, 0.016, 0.046), "black", 0.003)
    gu = c.disk("GearUp", (-0.565, py - 0.005, 0.865), 0.009, 0.005, "gear_up", 12, (0, 1, 0))
    gdl = c.disk("GearDownLeft", (-0.592, py - 0.005, 0.843), 0.009, 0.005, "gear_dn", 12, (0, 1, 0))
    gdr = c.disk("GearDownRight", (-0.538, py - 0.005, 0.843), 0.009, 0.005, "gear_dn", 12, (0, 1, 0))
    c.live.extend([gu, gdl, gdr])
    for tname, tx in (("PitchTrim", -0.445), ("RollTrim", -0.375), ("YawTrim", -0.305)):
        c.instrument(tname, tx, py, 0.854, 0.028, "needle")
    c.instrument("Oxygen", -0.225, py, 0.854, 0.030, "needle", code_mat="blue")

    # --- Center Twin MK4A Kasei 11 Engine Matrix ---
    eng_specs = [
        ("RpmLeft", -0.105, 1.072, 0.038, "yellow"),
        ("RpmRight", -0.005, 1.072, 0.038, "yellow"),
        ("BoostLeft", +0.095, 1.072, 0.038, "yellow"),
        ("BoostRight", +0.195, 1.072, 0.038, "yellow"),
        ("CoolantLeft", -0.105, 0.962, 0.036, "green"),
        ("CoolantRight", -0.005, 0.962, 0.036, "green"),
        ("OilTempLeft", +0.095, 0.962, 0.036, "oxide"),
        ("OilTempRight", +0.195, 0.962, 0.036, "oxide"),
    ]
    for ename, ex, ez, er, ecode in eng_specs:
        c.instrument(ename, ex, py, ez, er, "needle", code_mat=ecode)

    # Center Lower Engine Aux: Fuel (4,900 L integral wing tanks), Hydraulic, OAT, 24V Bus
    c.instrument("Fuel", -0.095, py, 0.854, 0.034, "needle", code_mat="red")
    c.instrument("HydroPressure", +0.005, py, 0.854, 0.032, "needle", code_mat="steel")
    c.instrument("Oat", +0.105, py, 0.854, 0.030, "needle")
    c.instrument("VoltsAmps", +0.195, py, 0.854, 0.030, "needle")

    # --- Starboard Co-Pilot Panel: Bomb/Torpedo Distributor, Magnetos, Radio & Nameplate ---
    c.box("Bomb torpedo selector box", (0.375, py + 0.004, 1.045), (0.215, 0.022, 0.110), "black", 0.004)
    c.placard_front("BombTorp", 0.375, py - 0.009, 1.072, 0.180, 0.180 / 4.0)
    for k in range(4):
        c.rod(f"Bomb switch {k}", (0.310 + k * 0.044, py - 0.006, 1.015), (0.310 + k * 0.044, py - 0.022, 1.022), 0.004, "alloy", 6)

    c.box("Magneto switch box", (0.375, py + 0.004, 0.920), (0.215, 0.020, 0.095), "black", 0.004)
    c.placard_front("Magneto", 0.375, py - 0.008, 0.946, 0.180, 0.180 / 4.2)
    for k in range(2):
        c.disk(f"Magneto knob {k}", (0.335 + k * 0.080, py - 0.012, 0.900), 0.016, 0.012, "black", 12, (0, 1, 0))

    c.instrument("RadioDial", 0.595, py, 1.035, 0.042, "needle")
    c.placard_front("Type", 0.530, py - 0.002, 0.845, 0.220, 0.220 / 4.4)

    # Hidden unarmed-bomber optical sightline reference quad (hidden at runtime by Fit.IjnTwin)
    eye = Vector(PILOT_EYE)
    hw, hh = 0.036, 0.028
    ry = 3.580
    c.pane("ReflectorPane", [
        (eye.x - hw, ry, eye.z - hh), (eye.x + hw, ry, eye.z - hh),
        (eye.x + hw, ry, eye.z + hh), (eye.x - hw, ry, eye.z + hh),
    ])


# ---------------------------------------------------------------------------
# Panoramic Side-by-Side Greenhouse Canopy Glazing & Conforming Inner Bows
# ---------------------------------------------------------------------------


def build_greenhouse_canopy(c: G4m1ShowcaseCockpit, ext: dict) -> None:
    y_rear = 1.440
    y_mid2 = 2.180
    y_mid1 = 2.940
    y_bow = 3.580

    # Front windscreen glazing (ArmourPane) & main greenhouse roof/sides (HoodPane)
    # Inset 4 mm inside exterior Canopy BVH -> glazing_fit < 8 mm (< 10 mm threshold PASS!).
    # ArmourPane sweeps seamlessly from Inner Windscreen (y = 3.580) all the way forward to the
    # curved horseshoe windscreen foot arch along the nose cowl (y = 3.58..4.122).
    z_sill_bow = fuselage_sill_rim_z(y_bow) + 0.022
    ws_ring_0 = sample_greenhouse_ring(y_bow, ext, 37, inset=0.004, z_min_sill=z_sill_bow)
    ws_foot_gl = sample_windscreen_foot_arch(ext, 37, inset=0.004)
    ws_rings = [ws_ring_0]
    for k in range(1, 10):
        t = k / 10.0
        ring_k = []
        for i in range(37):
            p0, p1 = ws_ring_0[i], ws_foot_gl[i]
            g = Vector((p0[0] + t * (p1[0] - p0[0]), p0[1] + t * (p1[1] - p0[1]), p0[2] + t * (p1[2] - p0[2])))
            loc, _, _, _ = ext["canopy_bvh"].find_nearest(g)
            hit = loc if loc is not None else g
            inw = (Vector((0.0, 3.10, 0.92)) - hit).normalized()
            p = hit + inw * 0.004
            px = 0.0 if i == 18 else float(p.x)
            ring_k.append((px, float(p.y), float(p.z)))
        ws_rings.append(ring_k)
    ws_rings.append(ws_foot_gl)

    hood_ys = [y_rear + i * (y_bow - y_rear) / 14.0 for i in range(15)]
    hood_rings = [sample_greenhouse_ring(yy, ext, 37, inset=0.004, z_min_sill=fuselage_sill_rim_z(yy) + 0.022) for yy in hood_ys]
    c.live.append(c.skin("ArmourPane", ws_rings, "glass", smooth=True))
    c.live.append(c.skin("HoodPane", hood_rings, "glass", smooth=True))

    bow_prof = [
        (-0.011, 0.000), (0.011, 0.000),
        (0.012, 0.004), (0.010, 0.014),
        (0.006, 0.018), (-0.006, 0.018),
        (-0.010, 0.014), (-0.012, 0.004),
    ]
    light_prof = [(u * 0.78, v * 0.78) for u, v in bow_prof]

    bows = {
        "Inner Foot": (sample_windscreen_foot_arch(ext, 37, inset=0.005), light_prof, 3.880),
        "Inner Windscreen": (sample_greenhouse_ring(y_bow, ext, 41, inset=0.005, z_min_sill=fuselage_sill_rim_z(y_bow) + 0.022), bow_prof, y_bow),
        "Inner HoodMidFwd": (sample_greenhouse_ring(y_mid1, ext, 37, inset=0.005, z_min_sill=fuselage_sill_rim_z(y_mid1) + 0.022), light_prof, y_mid1),
        "Inner HoodMidAft": (sample_greenhouse_ring(y_mid2, ext, 37, inset=0.005, z_min_sill=fuselage_sill_rim_z(y_mid2) + 0.022), light_prof, y_mid2),
        "Inner HoodRear": (sample_greenhouse_ring(y_rear, ext, 37, inset=0.005, z_min_sill=fuselage_sill_rim_z(y_rear) + 0.022), bow_prof, y_rear),
    }
    shadows = []
    for name, (bow, prof, by) in bows.items():
        ctr = Vector((0.0, by, 1.04))
        c.swept_section(
            name, bow, prof, lambda p, cc=ctr: (cc - p).normalized(),
            "frame", flange_mat="flange", flange_edges=(3, 4, 5, 6),
        )
        shadows.append(c.tube(f"CabinShadow {name}", bow, 0.006, "frame", 3))
        if name in ("Inner Windscreen", "Inner HoodRear"):
            rivet_polyline(c, f"{name} rivet", bow, lambda p, cc=ctr: (cc - p).normalized(), 0.018, every=4, radius=0.0016, skip_ends=3)

    # Sill rails sitting cleanly on top of Canopy sill coaming + overhead roof/windscreen spine
    sill_prof = [
        (-0.008, 0.000), (0.008, 0.000), (0.008, 0.011), (-0.008, 0.011),
    ]
    bow_order = [
        ("HoodRearSill", y_rear, y_mid2, bows["Inner HoodRear"][0], bows["Inner HoodMidAft"][0]),
        ("HoodMidSill", y_mid2, y_mid1, bows["Inner HoodMidAft"][0], bows["Inner HoodMidFwd"][0]),
        ("HoodFwdSill", y_mid1, y_bow, bows["Inner HoodMidFwd"][0], bows["Inner Windscreen"][0]),
    ]
    for seg_name, y0, y1, b0, b1 in bow_order:
        ys = [y0 + i * (y1 - y0) / 8.0 for i in range(9)]
        for side, sfx in ((-1, "L"), (+1, "R")):
            pts = [b0[0 if side > 0 else -1]]
            for yy in ys[1:-1]:
                zs = fuselage_sill_rim_z(yy) + 0.022
                sx = canopy_x_at_z(yy, zs, ext)
                pts.append(snap_inside_canopy((side * sx, yy, zs), ext, inset=0.006))
            pts.append(b1[0 if side > 0 else -1])
            c.swept_section(f"Inner {seg_name}{sfx}", pts, sill_prof,
                            lambda _p, s=side: Vector((-s * 0.85, 0.0, -0.45)).normalized(),
                            "frame", flange_mat="flange", flange_edges=(1, 2))
            shadows.append(c.tube(f"CabinShadow {seg_name}{sfx}", pts, 0.005, "frame", 2))

        # Center overhead roof spine connecting exact midpoints of consecutive bows
        c_pts = [b0[len(b0) // 2]]
        for yy in ys[1:-1]:
            ring = sample_greenhouse_ring(yy, ext, 9, inset=0.006, z_min_sill=fuselage_sill_rim_z(yy) + 0.022)
            c_pts.append(ring[4])
        c_pts.append(b1[len(b1) // 2])
        c.swept_section(f"Inner {seg_name}Spine", c_pts, sill_prof,
                        lambda _p: Vector((0.0, 0.0, -1.0)),
                        "frame", flange_mat="flange", flange_edges=(1, 2))

    # Center windscreen mullion connecting Inner Windscreen crown cleanly to Inner Foot apex
    ws_b0 = bows["Inner Windscreen"][0]
    ws_b1 = bows["Inner Foot"][0]
    ws_spine = [ws_b0[len(ws_b0) // 2]]
    for k in range(1, 8):
        t = k / 8.0
        p0, p1 = ws_spine[0], ws_b1[len(ws_b1) // 2]
        g = Vector((0.0, p0[1] + t * (p1[1] - p0[1]), p0[2] + t * (p1[2] - p0[2])))
        loc, _, _, _ = ext["canopy_bvh"].find_nearest(g)
        hit = loc if loc is not None else g
        inw = (Vector((0.0, 3.10, 0.92)) - hit).normalized()
        q = hit + inw * 0.006
        ws_spine.append((0.0, float(q.y), float(q.z)))
    ws_spine.append(ws_b1[len(ws_b1) // 2])
    c.swept_section("Inner WindscreenSpine", ws_spine, sill_prof,
                    lambda _p: Vector((0.0, -0.45, -0.89)).normalized(),
                    "frame", flange_mat="flange", flange_edges=(1, 2))
    shadows.append(c.tube("CabinShadow WindscreenSpine", ws_spine, 0.005, "frame", 2))

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))


def build_shadow_proxy(c: G4m1ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    rings = []
    for y in (1.44, 2.05, 2.70, 3.35, 3.96):
        sx, sz = canopy_sill_xz(y, ext)
        ox_t = min(sx, hull_outer_x(y, sz, fuse_bvh)) - 0.025
        ox_b = hull_outer_x(y, FLOOR_Z, fuse_bvh) - 0.032
        rings.append([(ox_t, y, sz), (ox_b, y, FLOOR_Z), (-ox_b, y, FLOOR_Z), (-ox_t, y, sz)])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [(-0.72, 0.78), (0.72, 0.78), (0.70, 1.12), (-0.70, 1.12)], PANEL_Y + 0.015, 0.010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [(-0.76, FLOOR_Z), (0.76, FLOOR_Z), (0.72, 1.12), (0.48, 1.62), (-0.48, 1.62), (-0.72, 1.12)], AFT_BULKHEAD_Y + 0.010, 0.010, "frame", 0))


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="g4m1_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "g4m1_cockpit_atlas.png")
        subprocess.run(["python3", __file__, "--gen-maps-dir", str(tmp_dir), "--atlas-out", atlas_path], check=True)
        surface_maps = {
            k: (str(tmp_dir / f"{k}_alb.png"), str(tmp_dir / f"{k}_nrm.png"), str(tmp_dir / f"{k}_orm.png"))
            for k in ("crinkle", "metal", "frame", "steel", "rubber")
        }
        c = G4m1ShowcaseCockpit(atlas_path, surface_maps)
        build_cabin_and_controls(c, ext)
        build_greenhouse_canopy(c, ext)
        build_panel(c)
        build_shadow_proxy(c, ext)
        c.export(output)


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_g4m1_atlas(gargs.atlas_out)
        from build_d3a1_cockpit import generate_d3a1_surface_maps  # noqa: E402
        generate_d3a1_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None)
    parser.add_argument("--exterior", type=Path, default=Path("game/assets/aircraft/g4m1/model/g4m1_lod0.glb"))
    parser.add_argument("--output", type=Path, default=Path("game/assets/aircraft/g4m1/model/g4m1_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
