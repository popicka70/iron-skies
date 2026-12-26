"""Shared ADR-0015 modular 3D gunner, turret & bombardier station kit (Spec 0095).

Copyright (c) Iron Skies contributors. All rights reserved.
100% original procedural bmesh geometry & PBR materials (Protected ADR-0015,
zero external images or meshes). See `LICENSE-ASSETS.md`.

Coordinate & Node Contract (Spec 0095 §2)
-----------------------------------------
* **Blender aircraft frame:** ``+X`` starboard (right), ``+Y`` forward (nose /
  weapon bore at rest), ``+Z`` up; metres, scale 1.0, origin at aircraft CoG.
* **glTF 2.0 / Godot aircraft frame** (``export_yup=True``): ``+X`` starboard,
  ``+Y`` up, ``-Z`` forward (bore). Mapping: ``(x, y, z)_bl -> (x, z, -y)_gd``.
* **Sim Body frame** (``gunners.json`` / ``bombing.json``): ``+X`` forward,
  ``+Y`` starboard, ``+Z`` down. Use :func:`body_to_blender` / :func:`blender_to_body`.
* **Canonical Turret & Station Hierarchy:**
  - ``Station_<id>_Root`` — station visibility root in unrotated aircraft frame.
  - ``TurretYaw_<id>`` — child of Root, rotates around Blender ``+Z`` by ``-az_rad``
    (Godot ``+Y`` by ``-az_rad``): ``0°`` nose, ``+90°`` starboard, ``180°`` tail.
  - ``TurretPitch_<id>`` — child of TurretYaw, rotates around local ``+X`` by
    ``+el_rad`` (identical in Godot; ``-90°`` straight down is gimbal-safe).
  - ``BarrelRecoil_<id>_<n>`` — per-barrel axial recoil group (bore ``+Y`` Bl / ``-Z`` Gd).
  - ``MuzzleRef_<id>_<n>`` — Empty child at exact muzzle tip for flash/smoke/brass.
  - ``MagazineDrum_<id>`` & ``ChargingHandle_<id>`` — drum/pan reload animation targets.
  - ``EyeTrack_<id>`` & ``EyeAds_<id>`` — Empties with local ``+Y`` Bl / ``-Z`` Gd
    strictly aligned along the unobstructed sightline.
  - ``SightCombiner_<id>`` — collimated glass quad (``sight_combiner_glass``, UV ``[0..1]``).

Self-test:
    flock /tmp/iron-skies-blender.lock blender --background \\
        --python tools/blender/gunner_station_kit.py -- \\
        --self-test ~/.cache/iron-skies/kit-builder/selftest
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Iterable, Sequence

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gunsight_geometry import corner_ear  # noqa: E402

Vec3 = tuple[float, float, float]


# ---------------------------------------------------------------------------
# Coordinate & hierarchy helpers
# ---------------------------------------------------------------------------


def body_to_blender(pt: Sequence[float]) -> Vec3:
    return (float(pt[1]), float(pt[0]), -float(pt[2]))

def blender_to_body(pt: Sequence[float]) -> Vec3:
    return (float(pt[1]), float(pt[0]), -float(pt[2]))

def az_el_to_blender_dir(az_deg: float, el_deg: float) -> Vector:
    az, el = math.radians(az_deg), math.radians(el_deg)
    return Vector((math.cos(el) * math.sin(az), math.cos(el) * math.cos(az), math.sin(el))).normalized()

def _dir_to_euler_bl(forward_dir: Sequence[float], up_hint: Vec3 = (0.0, 0.0, 1.0)) -> Euler:
    fwd = Vector(forward_dir)
    if fwd.length_squared < 1e-10:
        return Euler((0.0, 0.0, 0.0), "XYZ")
    fwd.normalize()
    up = Vector(up_hint)
    if abs(fwd.dot(up)) > 0.97:
        up = Vector((0.0, 1.0, 0.0)) if abs(fwd.y) < 0.9 else Vector((1.0, 0.0, 0.0))
    r = fwd.cross(up).normalized()
    u = r.cross(fwd).normalized()
    return Matrix(((r.x, fwd.x, u.x), (r.y, fwd.y, u.y), (r.z, fwd.z, u.z))).to_euler("XYZ")


def create_empty(name: str, location: Sequence[float], parent: bpy.types.Object | None, collection: bpy.types.Collection,
                 rotation_euler: Sequence[float] = (0.0, 0.0, 0.0), display_size: float = 0.08) -> bpy.types.Object:
    obj = bpy.data.objects.new(name, None)
    obj.empty_display_type, obj.empty_display_size = "ARROWS", display_size
    obj.location, obj.rotation_euler = tuple(location), Euler(tuple(rotation_euler), "XYZ")
    collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    return obj


def create_station_hierarchy(station_id: str, pivot_bl: Sequence[float], collection: bpy.types.Collection, *,
                             start_az_deg: float = 0.0, start_el_deg: float = 0.0, pitch_offset: Vec3 = (0.0, 0.0, 0.0),
                             parent: bpy.types.Object | None = None) -> dict[str, bpy.types.Object]:
    """Create canonical `Station_<id>_Root -> TurretYaw_<id> -> TurretPitch_<id>`."""
    root = create_empty(f"Station_{station_id}_Root", pivot_bl, parent, collection, display_size=0.14)
    yaw = create_empty(f"TurretYaw_{station_id}", (0.0, 0.0, 0.0), root, collection, (0.0, 0.0, -math.radians(start_az_deg)), 0.12)
    pitch = create_empty(f"TurretPitch_{station_id}", pitch_offset, yaw, collection, (math.radians(start_el_deg), 0.0, 0.0), 0.10)
    return {"root": root, "yaw": yaw, "pitch": pitch}


# ---------------------------------------------------------------------------
# Authentic WW2 PBR Material Palette (19 named materials)
# ---------------------------------------------------------------------------


def _srgb(r: float, g: float, b: float) -> Vec3:
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (r, g, b))


# (sRGB, roughness, metallic, alpha, double_sided, emission_srgb, emission_strength, ior)
MATERIAL_PALETTE: dict[str, tuple] = {
    "ana611_interior_green": ((0.27, 0.34, 0.21), 0.72, 0.08, 1.00, True,  None, 0.0, 1.45),
    "zinc_chromate_yellow":  ((0.56, 0.54, 0.22), 0.68, 0.12, 1.00, True,  None, 0.0, 1.45),
    "raf_grey_green":        ((0.40, 0.48, 0.40), 0.74, 0.06, 1.00, True,  None, 0.0, 1.45),
    "rlm66_dark_grey":       ((0.20, 0.22, 0.24), 0.76, 0.08, 1.00, True,  None, 0.0, 1.45),
    "rlm02_grau":            ((0.47, 0.48, 0.41), 0.72, 0.10, 1.00, True,  None, 0.0, 1.45),
    "gunmetal_parkerized":   ((0.18, 0.19, 0.20), 0.46, 0.82, 1.00, False, None, 0.0, 1.50),
    "gunmetal_blued":        ((0.12, 0.14, 0.17), 0.34, 0.88, 1.00, False, None, 0.0, 1.50),
    "steel_machined":        ((0.56, 0.57, 0.59), 0.28, 0.92, 1.00, False, None, 0.0, 1.50),
    "brass_casings":         ((0.76, 0.60, 0.25), 0.26, 0.94, 1.00, False, None, 0.0, 1.50),
    "aluminum_bare":         ((0.70, 0.72, 0.74), 0.36, 0.88, 1.00, True,  None, 0.0, 1.50),
    "rubber_grip":           ((0.10, 0.10, 0.11), 0.86, 0.00, 1.00, False, None, 0.0, 1.45),
    "leather_brown":         ((0.28, 0.16, 0.10), 0.78, 0.00, 1.00, False, None, 0.0, 1.45),
    "canvas_olive":          ((0.33, 0.35, 0.23), 0.92, 0.00, 1.00, True,  None, 0.0, 1.45),
    "perspex_clear":         ((0.74, 0.85, 0.81), 0.05, 0.00, 0.08, True,  None, 0.0, 1.49),
    "sight_combiner_glass":  ((0.54, 0.82, 0.72), 0.025, 0.00, 0.10, True, None, 0.0, 1.52),
    "geodetic_alloy":        ((0.54, 0.55, 0.52), 0.48, 0.78, 1.00, True,  None, 0.0, 1.50),
    "corrugated_alu":        ((0.58, 0.60, 0.58), 0.44, 0.76, 1.00, True,  None, 0.0, 1.50),
    "warning_lamp_red":      ((0.72, 0.09, 0.07), 0.18, 0.04, 1.00, False, (0.95, 0.12, 0.08), 1.4, 1.50),
    "crt_phosphor_green":    ((0.08, 0.26, 0.12), 0.12, 0.00, 1.00, False, (0.18, 0.92, 0.34), 1.2, 1.50),
}


def get_or_create_material(name: str, *, double_sided: bool | None = None) -> bpy.types.Material:
    """Return cached authentic WW2 PBR material from :data:`MATERIAL_PALETTE`."""
    key = name if name in MATERIAL_PALETTE else "gunmetal_parkerized"
    srgb, rough, metal, alpha, pal_ds, emis_srgb, emis_str, ior = MATERIAL_PALETTE[key]
    ds = pal_ds if double_sided is None else double_sided
    mat_name = f"{key}_ds" if (ds and not pal_ds) else key
    if (existing := bpy.data.materials.get(mat_name)) is not None:
        return existing
    mat = bpy.data.materials.new(mat_name)
    mat.use_nodes, mat.use_backface_culling = True, not ds
    if hasattr(mat, "blend_method"):
        mat.blend_method = "BLEND" if alpha < 0.99 else "OPAQUE"
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "BLENDED" if alpha < 0.99 else "DITHERED"
    if (bsdf := mat.node_tree.nodes.get("Principled BSDF")) is not None:
        bsdf.inputs["Base Color"].default_value = (*_srgb(*srgb), 1.0)
        bsdf.inputs["Roughness"].default_value, bsdf.inputs["Metallic"].default_value = rough, metal
        bsdf.inputs["IOR"].default_value = ior
        if alpha < 0.99:
            bsdf.inputs["Alpha"].default_value = alpha
            if "Specular IOR Level" in bsdf.inputs:
                bsdf.inputs["Specular IOR Level"].default_value = 0.72
        if emis_srgb is not None and emis_str > 0.0 and "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = (*_srgb(*emis_srgb), 1.0)
            bsdf.inputs["Emission Strength"].default_value = emis_str
    return mat


def _ortho_frame(axis: Vector) -> tuple[Vector, Vector, Vector]:
    n = axis.normalized()
    u = n.cross(Vector((0.0, 0.0, 1.0)) if abs(n.z) < 0.9 else Vector((1.0, 0.0, 0.0))).normalized()
    return u, n.cross(u).normalized(), n


def ensure_inward_normals(obj: bpy.types.Object, eye_local: Sequence[float]) -> float:
    """Orient all faces inward toward `eye_local`; return inward-facing ratio [0..1]."""
    eye, bm = Vector(eye_local), bmesh.new()
    bm.from_mesh(obj.data)
    bm.normal_update()
    for f in bm.faces:
        if f.calc_area() >= 1e-9 and f.normal.dot(eye - f.calc_center_median()) < 0.0:
            f.normal_flip()
    bm.normal_update()
    valid = [f for f in bm.faces if f.calc_area() >= 1e-9]
    ok = sum(1 for f in valid if f.normal.dot(eye - f.calc_center_median()) >= -1e-6)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return ok / max(1, len(valid))


def _add_face_safe(bm: bmesh.types.BMesh, verts) -> bmesh.types.BMFace | None:
    try:
        return bm.faces.new(verts)
    except ValueError:
        return None


class MeshBuilder:
    """Compact multi-material bmesh builder for crisp WW2 mechanical & interior art."""

    def __init__(self, *, default_double_sided: bool = False) -> None:
        self.bm, self.mats, self._mat_map, self._default_ds = bmesh.new(), [], {}, default_double_sided

    def mat_idx(self, name: str, *, double_sided: bool | None = None) -> int:
        mat = get_or_create_material(name, double_sided=True if (double_sided is True or self._default_ds) else double_sided)
        if (idx := self._mat_map.get(mat.name)) is None:
            idx = len(self.mats)
            self.mats.append(mat)
            self._mat_map[mat.name] = idx
        return idx

    def _tag(self, faces: Iterable[bmesh.types.BMFace | None], m_idx: int) -> None:
        for f in faces:
            if f is not None and f.is_valid:
                f.material_index, f.smooth = m_idx, True

    def box(self, center: Sequence[float], size: Sequence[float], mat: str, *,
            bevel: float = 0.0, rot: Sequence[float] | None = None, double_sided: bool | None = None) -> None:
        m_idx = self.mat_idx(mat, double_sided=double_sided)
        xf = Matrix.Translation(Vector(center))
        if rot is not None:
            xf = xf @ Euler(tuple(rot), "XYZ").to_matrix().to_4x4()
        verts = bmesh.ops.create_cube(self.bm, size=1.0, matrix=xf @ Matrix.Diagonal((*size, 1.0)))["verts"]
        faces = list({f for v in verts for f in v.link_faces})
        if bevel > 0.0:
            bv = bmesh.ops.bevel(self.bm, geom=list({e for f in faces for e in f.edges}), offset=bevel, segments=1, affect="EDGES", clamp_overlap=True)
            faces = list(set(faces) | set(bv.get("faces", [])))
        self._tag(faces, m_idx)

    def cyl(self, p0: Sequence[float], p1: Sequence[float], r0: float, r1: float | None = None,
            mat: str = "gunmetal_parkerized", *, segs: int = 16, caps: bool = True, double_sided: bool | None = None) -> None:
        a, b = Vector(p0), Vector(p1)
        if (b - a).length < 1e-6:
            return
        re, m_idx = (r0 if r1 is None else r1), self.mat_idx(mat, double_sided=double_sided)
        u, v, _ = _ortho_frame(b - a)
        ds = [u * math.cos(2.0 * math.pi * k / segs) + v * math.sin(2.0 * math.pi * k / segs) for k in range(segs)]
        ra, rb = [self.bm.verts.new(a + d * r0) for d in ds], [self.bm.verts.new(b + d * re) for d in ds]
        faces = [self.bm.faces.new((ra[k], ra[(k + 1) % segs], rb[(k + 1) % segs], rb[k])) for k in range(segs)]
        if caps and r0 > 1e-5:
            faces.append(self.bm.faces.new(list(reversed(ra))))
        if caps and re > 1e-5:
            faces.append(self.bm.faces.new(rb))
        self._tag(faces, m_idx)

    def ring(self, center: Sequence[float], axis: Sequence[float], r_maj: float, r_min: float,
             mat: str, *, segs: int = 24, tube_segs: int = 8) -> None:
        c, (u, v, n), m_idx = Vector(center), _ortho_frame(Vector(axis)), self.mat_idx(mat)
        rings = []
        for i in range(segs):
            rd = u * math.cos(2.0 * math.pi * i / segs) + v * math.sin(2.0 * math.pi * i / segs)
            rc = c + rd * r_maj
            rings.append([self.bm.verts.new(rc + (rd * math.cos(2.0 * math.pi * j / tube_segs) + n * math.sin(2.0 * math.pi * j / tube_segs)) * r_min)
                          for j in range(tube_segs)])
        self._tag([self.bm.faces.new((rings[i][j], rings[(i + 1) % segs][j], rings[(i + 1) % segs][(j + 1) % tube_segs], rings[i][(j + 1) % tube_segs]))
                   for i in range(segs) for j in range(tube_segs)], m_idx)

    def tube(self, pts: Sequence[Sequence[float]], r: float, mat: str, *, segs: int = 8, closed: bool = False) -> None:
        vecs = [Vector(p) for p in pts]
        if len(vecs) < 2:
            return
        m_idx, rings = self.mat_idx(mat), []
        for i, p in enumerate(vecs):
            u, v, _ = _ortho_frame((vecs[1] - vecs[0]) if i == 0 else ((vecs[-1] - vecs[-2]) if i == len(vecs) - 1 else (vecs[i + 1] - vecs[i - 1])))
            rings.append([self.bm.verts.new(p + (u * math.cos(2.0 * math.pi * k / segs) + v * math.sin(2.0 * math.pi * k / segs)) * r) for k in range(segs)])
        faces = [self.bm.faces.new((rings[i][k], rings[i][(k + 1) % segs], rings[(i + 1) % len(vecs)][(k + 1) % segs], rings[(i + 1) % len(vecs)][k]))
                 for i in range(len(vecs) if closed else len(vecs) - 1) for k in range(segs)]
        if not closed:
            faces.extend((self.bm.faces.new(list(reversed(rings[0]))), self.bm.faces.new(rings[-1])))
        self._tag(faces, m_idx)

    def perforated_jacket(self, p0: Sequence[float], p1: Sequence[float], r_out: float, r_bar: float,
                          mat: str = "gunmetal_parkerized", *, rings: int = 6, bars: int = 6) -> None:
        a, b = Vector(p0), Vector(p1)
        u, v, n = _ortho_frame(b - a)
        for i in range(rings + 1):
            c, w = a.lerp(b, i / rings), (0.014 if i in (0, rings) else 0.009)
            self.cyl(c - n * (w * 0.5), c + n * (w * 0.5), r_out, r_out, mat, segs=16)
        for k in range(bars):
            off = (u * math.cos(2.0 * math.pi * k / bars) + v * math.sin(2.0 * math.pi * k / bars)) * (r_out - r_bar * 0.85)
            self.cyl(a + off, b + off, r_bar, r_bar, mat, segs=6, caps=False)

    def fin_jacket(self, p0: Sequence[float], p1: Sequence[float], r_core: float, r_fin: float,
                   mat: str = "gunmetal_blued", *, fins: int = 10) -> None:
        a, b = Vector(p0), Vector(p1)
        n = (b - a).normalized()
        self.cyl(a, b, r_core, r_core, mat, segs=14)
        for i in range(fins):
            c = a.lerp(b, (i + 0.5) / fins)
            self.cyl(c - n * 0.004, c + n * 0.004, r_fin, r_fin, mat, segs=14)

    def brass_belt(self, pts: Sequence[Sequence[float]], *, cart_len: float = 0.075, cart_r: float = 0.006, count: int = 6) -> None:
        vecs = [Vector(p) for p in pts]
        for i in range(count if len(vecs) >= 2 else 0):
            sf = (i / max(1, count - 1)) * (len(vecs) - 1)
            idx = min(len(vecs) - 2, int(sf))
            p = vecs[idx].lerp(vecs[idx + 1], sf - idx)
            self.cyl((p.x, p.y - cart_len * 0.45, p.z), (p.x, p.y + cart_len * 0.55, p.z), cart_r, cart_r * 0.55, "brass_casings", segs=8)
            self.box((p.x, p.y - cart_len * 0.08, p.z), (cart_r * 2.4, 0.014, cart_r * 2.2), "gunmetal_parkerized")

    def quad_face(self, corners: Sequence[Sequence[float]], mat: str, *,
                  double_sided: bool | None = None, uvs: Sequence[tuple[float, float]] | None = None) -> None:
        f = self.bm.faces.new([self.bm.verts.new(Vector(p)) for p in corners])
        f.material_index, f.smooth = self.mat_idx(mat, double_sided=double_sided), False
        if uvs is not None:
            uv_layer = self.bm.loops.layers.uv.verify()
            for lp, uv in zip(f.loops, uvs):
                lp[uv_layer].uv = uv

    def raw_mesh(self, verts: Sequence[Sequence[float]], faces: Sequence[Sequence[int]], mat: str) -> None:
        bvs = [self.bm.verts.new(Vector(v)) for v in verts]
        self._tag([_add_face_safe(self.bm, [bvs[i] for i in fc]) for fc in faces], self.mat_idx(mat))

    def inward_shell(self, rings: Sequence[Sequence[Sequence[float]]], mat: str, eye_ref: Sequence[float], *,
                     closed_ring: bool = True, cap_lo: bool = False, cap_hi: bool = False) -> None:
        """Loft interior shell rings with every face normal oriented strictly toward `eye_ref`."""
        m_idx, eye = self.mat_idx(mat, double_sided=True), Vector(eye_ref)
        bm_r = [[self.bm.verts.new(Vector(p)) for p in ring] for ring in rings]
        nr = len(bm_r[0])
        faces = [_add_face_safe(self.bm, (bm_r[i][j], bm_r[i][(j + 1) % nr], bm_r[i + 1][(j + 1) % nr], bm_r[i + 1][j]))
                 for i in range(len(bm_r) - 1) for j in range(nr if closed_ring else nr - 1)]
        if cap_lo and nr >= 3:
            faces.append(_add_face_safe(self.bm, bm_r[0]))
        if cap_hi and nr >= 3:
            faces.append(_add_face_safe(self.bm, list(reversed(bm_r[-1]))))
        self.bm.normal_update()
        for f in faces:
            if f is not None:
                if f.normal.dot(eye - f.calc_center_median()) < 0.0:
                    f.normal_flip()
                f.material_index, f.smooth = m_idx, True

    def finish(self, name: str, parent: bpy.types.Object | None, collection: bpy.types.Collection, *,
               location: Sequence[float] = (0.0, 0.0, 0.0), smooth: bool = True, split_deg: float = 42.0,
               eye_ref: Sequence[float] | None = None, preserve_uvs: bool = False) -> bpy.types.Object:
        bmesh.ops.dissolve_degenerate(self.bm, dist=1e-5, edges=list(self.bm.edges))
        if (bad := [f for f in self.bm.faces if f.calc_area() < 1e-8]):
            bmesh.ops.delete(self.bm, geom=bad, context="FACES")
        if eye_ref is None:
            bmesh.ops.recalc_face_normals(self.bm, faces=list(self.bm.faces))
        else:
            self.bm.normal_update()
            eye = Vector(eye_ref)
            for f in self.bm.faces:
                if f.normal.dot(eye - f.calc_center_median()) < 0.0:
                    f.normal_flip()
        uv_layer = self.bm.loops.layers.uv.verify()
        if not preserve_uvs:
            for f in self.bm.faces:
                ax, ay, az = abs(f.normal.x), abs(f.normal.y), abs(f.normal.z)
                for lp in f.loops:
                    co = lp.vert.co
                    lp[uv_layer].uv = (co.x * 2.0, co.y * 2.0) if (az >= ax and az >= ay) else (
                        (co.x * 2.0, co.z * 2.0) if ay >= ax else (co.y * 2.0, co.z * 2.0))
        mesh = bpy.data.meshes.new(name)
        self.bm.to_mesh(mesh)
        self.bm.free()
        mesh.update()
        if mesh.uv_layers:
            mesh.uv_layers[0].name = "UVMap"
        for m in self.mats:
            mesh.materials.append(m)
        obj = bpy.data.objects.new(name, mesh)
        obj.location = tuple(location)
        collection.objects.link(obj)
        if parent is not None:
            obj.parent = parent
        if smooth:
            for p in mesh.polygons:
                p.use_smooth = True
            mod = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
            mod.split_angle, mod.use_edge_angle = math.radians(split_deg), True
        return obj


# ---------------------------------------------------------------------------
# 10 High-Detail WW2 Defensive Weapon Builders (local +Y = bore)
# ---------------------------------------------------------------------------


def _build_barrel_recoil(
    station_id: str, idx: int, origin: Vec3, barrel_len: float, parent: bpy.types.Object,
    collection: bpy.types.Collection, *, jacket_len: float, r_jacket: float, r_barrel: float,
    flash_len: float = 0.09, flash_r: float = 0.022, jacket_style: str = "perforated",
    mat_jacket: str = "gunmetal_parkerized", mat_barrel: str = "gunmetal_blued", has_gas_tube: bool = False,
) -> tuple[bpy.types.Object, bpy.types.Object]:
    mb = MeshBuilder()
    tip_y = max(0.10, barrel_len - flash_len)
    mb.cyl((0.0, 0.0, 0.0), (0.0, tip_y, 0.0), r_barrel * 1.18, r_barrel, mat_barrel, segs=16)
    if jacket_style == "perforated" and jacket_len > 0.05:
        mb.perforated_jacket((0.0, 0.02, 0.0), (0.0, jacket_len, 0.0), r_jacket, r_jacket * 0.17, mat_jacket)
    elif jacket_style == "fins" and jacket_len > 0.05:
        mb.fin_jacket((0.0, 0.03, 0.0), (0.0, jacket_len, 0.0), r_barrel * 1.35, r_jacket, mat_jacket, fins=11)
    elif jacket_style == "shroud" and jacket_len > 0.05:
        mb.cyl((0.0, 0.0, 0.0), (0.0, jacket_len, 0.0), r_jacket, r_jacket * 0.90, mat_jacket, segs=16)
        mb.ring((0.0, jacket_len, 0.0), (0.0, 1.0, 0.0), r_jacket * 0.92, 0.005, "steel_machined", segs=16, tube_segs=6)
    if has_gas_tube:
        mb.cyl((0.0, 0.04, -r_jacket * 1.15), (0.0, jacket_len * 0.92, -r_jacket * 1.15), 0.009, 0.009, mat_jacket, segs=10)
        mb.box((0.0, jacket_len * 0.92, -r_jacket * 0.6), (0.016, 0.022, r_jacket * 1.1), mat_jacket)
    mb.cyl((0.0, tip_y, 0.0), (0.0, barrel_len, 0.0), r_barrel * 1.05, flash_r, mat_barrel, segs=16)
    mb.cyl((0.0, barrel_len - 0.005, 0.0), (0.0, barrel_len + 0.001, 0.0), r_barrel * 0.65, r_barrel * 0.65, "rubber_grip", segs=12)
    recoil = mb.finish(f"BarrelRecoil_{station_id}_{idx}", parent, collection, location=origin)
    muzzle = create_empty(f"MuzzleRef_{station_id}_{idx}", (0.0, barrel_len, 0.0), recoil, collection, display_size=0.05)
    return recoil, muzzle


def _add_m2_receiver(mb: MeshBuilder, cx: float, cy: float, cz: float, *, with_spades: bool = True) -> None:
    mb.box((cx, cy, cz), (0.092, 0.44, 0.125), "gunmetal_parkerized", bevel=0.006)
    mb.box((cx, cy + 0.02, cz + 0.068), (0.082, 0.34, 0.020), "gunmetal_blued", bevel=0.003)
    mb.cyl((cx, cy + 0.22, cz + 0.01), (cx, cy + 0.30, cz + 0.01), 0.036, 0.032, "steel_machined", segs=16)
    mb.box((cx, cy - 0.16, cz - 0.072), (0.062, 0.11, 0.028), "gunmetal_parkerized")
    if with_spades:
        mb.box((cx, cy - 0.235, cz), (0.11, 0.036, 0.11), "steel_machined", bevel=0.004)
        mb.cyl((cx, cy - 0.25, cz - 0.02), (cx, cy - 0.31, cz - 0.02), 0.018, 0.016, "gunmetal_parkerized", segs=12)
        for sx in (-1.0, 1.0):
            mb.cyl((cx + sx * 0.068, cy - 0.295, cz - 0.062), (cx + sx * 0.068, cy - 0.295, cz + 0.052), 0.014, 0.014, "rubber_grip", segs=12)
            mb.box((cx + sx * 0.044, cy - 0.265, cz + 0.052), (0.055, 0.016, 0.012), "steel_machined")
            mb.box((cx + sx * 0.044, cy - 0.265, cz - 0.062), (0.055, 0.016, 0.012), "steel_machined")
        mb.box((cx, cy - 0.262, cz + 0.028), (0.052, 0.014, 0.022), "brass_casings", bevel=0.002)


def _add_charging_handle(station_id: str, origin: Vec3, side: float, parent: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    mb = MeshBuilder()
    mb.cyl((0.0, 0.0, 0.0), (side * 0.055, 0.0, 0.0), 0.007, 0.007, "steel_machined", segs=10)
    mb.cyl((side * 0.055, 0.0, -0.018), (side * 0.055, 0.0, 0.018), 0.013, 0.013, "rubber_grip", segs=12)
    return mb.finish(f"ChargingHandle_{station_id}", parent, col, location=origin)


def _weapon_result(body, recoils, muzzles, sight_origin, eye_track, mag=None, handle=None) -> dict:
    return {"body": body, "recoil_nodes": recoils, "muzzle_nodes": muzzles, "magazine_node": mag,
            "charging_node": handle, "recommended_sight_origin": sight_origin, "recommended_eye_track": eye_track}


def build_weapon_m2_50_single(station_id: str, parent: bpy.types.Object, collection: bpy.types.Collection,
                              *, barrel_length: float = 0.92, location: Vec3 = (0.0, 0.0, 0.0)) -> dict:
    """Flexible single .50 AN/M2 with perforated jacket, spade grips, ammo box & brass belt."""
    lx, ly, lz = location
    mb = MeshBuilder()
    _add_m2_receiver(mb, lx, ly - 0.08, lz, with_spades=True)
    mb.cyl((lx, ly + 0.02, lz - 0.06), (lx, ly + 0.02, lz - 0.19), 0.020, 0.024, "steel_machined", segs=14)
    mb.box((lx - 0.145, ly - 0.04, lz - 0.04), (0.11, 0.26, 0.18), "ana611_interior_green", bevel=0.005)
    mb.brass_belt([(lx - 0.11, ly - 0.02, lz + 0.04), (lx - 0.048, ly - 0.01, lz + 0.03)], cart_len=0.11, cart_r=0.0075, count=5)
    body = mb.finish(f"Weapon_{station_id}_M2Single", parent, collection)
    r, m = _build_barrel_recoil(station_id, 0, (lx, ly + 0.22, lz + 0.01), barrel_length, parent, collection,
                                jacket_len=min(0.46, barrel_length * 0.56), r_jacket=0.032, r_barrel=0.016, flash_len=0.08, flash_r=0.024)
    handle = _add_charging_handle(station_id, (lx + 0.048, ly - 0.14, lz + 0.01), 1.0, parent, collection)
    return _weapon_result(body, [r], [m], (lx, ly + 0.06, lz + 0.14), (lx, ly - 0.50, lz + 0.145), handle=handle)


def build_weapon_m2_50_twin(station_id: str, parent: bpy.types.Object, collection: bpy.types.Collection,
                            *, barrel_spacing: float = 0.28, barrel_length: float = 0.92, location: Vec3 = (0.0, 0.0, 0.0)) -> dict:
    """Twin .50 AN/M2 turret cradle with trunnions, elevation sector, chutes & twin control grips."""
    lx, ly, lz = location
    half = barrel_spacing * 0.5
    mb = MeshBuilder()
    for sx in (-half, half):
        _add_m2_receiver(mb, lx + sx, ly - 0.06, lz, with_spades=False)
        mb.box((lx + sx * 1.48, ly - 0.08, lz - 0.03), (0.055, 0.22, 0.14), "aluminum_bare", bevel=0.004)
        mb.brass_belt([(lx + sx * 1.42, ly - 0.05, lz + 0.03), (lx + sx * 1.06, ly - 0.04, lz + 0.02)], cart_len=0.10, cart_r=0.007, count=4)
    mb.box((lx, ly - 0.04, lz - 0.085), (barrel_spacing + 0.16, 0.18, 0.034), "aluminum_bare", bevel=0.005)
    mb.cyl((lx - half - 0.09, ly + 0.02, lz), (lx + half + 0.09, ly + 0.02, lz), 0.022, 0.022, "steel_machined", segs=14)
    mb.ring((lx, ly - 0.02, lz - 0.14), (1.0, 0.0, 0.0), 0.11, 0.012, "steel_machined", segs=18, tube_segs=6)
    mb.box((lx, ly - 0.26, lz - 0.05), (0.20, 0.035, 0.030), "gunmetal_parkerized", bevel=0.004)
    for sx in (-0.088, 0.088):
        mb.cyl((lx + sx, ly - 0.28, lz - 0.12), (lx + sx, ly - 0.28, lz - 0.01), 0.015, 0.015, "rubber_grip", segs=12)
        mb.box((lx + sx, ly - 0.265, lz - 0.03), (0.012, 0.022, 0.028), "brass_casings")
    body = mb.finish(f"Weapon_{station_id}_M2Twin", parent, collection)
    pairs = [_build_barrel_recoil(station_id, i, (lx + sx, ly + 0.24, lz + 0.01), barrel_length, parent, collection,
                                  jacket_len=min(0.46, barrel_length * 0.56), r_jacket=0.031, r_barrel=0.0155, flash_len=0.08, flash_r=0.023)
             for i, sx in enumerate((-half, half))]
    return _weapon_result(body, [p[0] for p in pairs], [p[1] for p in pairs], (lx, ly + 0.04, lz + 0.13), (lx, ly - 0.44, lz + 0.15))


def _add_browning303_breech(mb: MeshBuilder, x: float, y: float, z: float, side_sign: float) -> None:
    mb.box((x, y, z), (0.068, 0.34, 0.102), "gunmetal_blued", bevel=0.005)
    mb.box((x, y + 0.01, z + 0.056), (0.058, 0.26, 0.016), "gunmetal_parkerized", bevel=0.002)
    mb.cyl((x, y + 0.17, z + 0.006), (x, y + 0.22, z + 0.006), 0.024, 0.021, "steel_machined", segs=14)
    mb.tube([(x + side_sign * 0.04, y + 0.02, z + 0.01), (x + side_sign * 0.11, y - 0.02, z - 0.04),
             (x + side_sign * 0.12, y - 0.08, z - 0.16)], 0.024, "raf_grey_green", segs=8)
    mb.brass_belt([(x + side_sign * 0.09, y + 0.01, z - 0.01), (x + side_sign * 0.038, y + 0.02, z + 0.01)], cart_len=0.068, cart_r=0.005, count=5)


def build_weapon_browning303_twin(station_id: str, parent: bpy.types.Object, collection: bpy.types.Collection,
                                  *, barrel_spacing: float = 0.28, barrel_length: float = 0.62, location: Vec3 = (0.0, 0.0, 0.0)) -> dict:
    """Frazer-Nash FN.5/FN.50 twin .303 Browning Mk II with Palmer hydraulic handlebars."""
    lx, ly, lz = location
    half = barrel_spacing * 0.5
    mb = MeshBuilder()
    for sx, sgn in ((-half, -1.0), (half, 1.0)):
        _add_browning303_breech(mb, lx + sx, ly - 0.05, lz, sgn)
    mb.box((lx, ly - 0.04, lz - 0.072), (barrel_spacing + 0.12, 0.14, 0.026), "raf_grey_green", bevel=0.004)
    mb.cyl((lx, ly - 0.14, lz - 0.22), (lx, ly - 0.18, lz - 0.05), 0.022, 0.018, "raf_grey_green", segs=12)
    mb.tube([(lx - 0.14, ly - 0.22, lz - 0.05), (lx - 0.06, ly - 0.19, lz - 0.05),
             (lx + 0.06, ly - 0.19, lz - 0.05), (lx + 0.14, ly - 0.22, lz - 0.05)], 0.012, "steel_machined", segs=10)
    for sx in (-0.14, 0.14):
        mb.cyl((lx + sx, ly - 0.22, lz - 0.095), (lx + sx, ly - 0.22, lz - 0.01), 0.014, 0.014, "rubber_grip", segs=12)
    body = mb.finish(f"Weapon_{station_id}_Browning303Twin", parent, collection)
    pairs = [_build_barrel_recoil(station_id, i, (lx + sx, ly + 0.17, lz + 0.006), barrel_length, parent, collection,
                                  jacket_len=min(0.32, barrel_length * 0.52), r_jacket=0.021, r_barrel=0.011, flash_len=0.07, flash_r=0.019)
             for i, sx in enumerate((-half, half))]
    return _weapon_result(body, [p[0] for p in pairs], [p[1] for p in pairs], (lx, ly + 0.05, lz + 0.12), (lx, ly - 0.42, lz + 0.14))


def build_weapon_browning303_quad(station_id: str, parent: bpy.types.Object, collection: bpy.types.Collection,
                                  *, inner_spacing: float = 0.36, outer_spacing: float = 0.56,
                                  barrel_length: float = 0.62, location: Vec3 = (0.0, 0.0, 0.0)) -> dict:
    """FN.20 / Boulton Paul quad .303 Browning Mk II (2L+2R breeches, armor plate & handles)."""
    lx, ly, lz = location
    xs = (-outer_spacing * 0.5, -inner_spacing * 0.5, inner_spacing * 0.5, outer_spacing * 0.5)
    mb = MeshBuilder()
    for sx in xs:
        _add_browning303_breech(mb, lx + sx, ly - 0.05, lz, -1.0 if sx < 0 else 1.0)
    mb.box((lx, ly + 0.02, lz - 0.14), (inner_spacing - 0.08, 0.018, 0.22), "raf_grey_green", bevel=0.003)
    mb.box((lx, ly - 0.04, lz - 0.075), (outer_spacing + 0.14, 0.12, 0.028), "raf_grey_green", bevel=0.004)
    mb.cyl((lx, ly - 0.14, lz - 0.24), (lx, ly - 0.18, lz - 0.06), 0.024, 0.020, "raf_grey_green", segs=12)
    for sx in (-0.12, 0.12):
        mb.cyl((lx + sx, ly - 0.22, lz - 0.11), (lx + sx, ly - 0.22, lz - 0.02), 0.015, 0.015, "rubber_grip", segs=12)
        mb.cyl((lx, ly - 0.18, lz - 0.06), (lx + sx, ly - 0.22, lz - 0.06), 0.011, 0.011, "steel_machined", segs=8)
    body = mb.finish(f"Weapon_{station_id}_Browning303Quad", parent, collection)
    pairs = [_build_barrel_recoil(station_id, i, (lx + sx, ly + 0.17, lz + 0.006), barrel_length, parent, collection,
                                  jacket_len=min(0.32, barrel_length * 0.52), r_jacket=0.021, r_barrel=0.011, flash_len=0.07, flash_r=0.019)
             for i, sx in enumerate(xs)]
    return _weapon_result(body, [p[0] for p in pairs], [p[1] for p in pairs], (lx, ly + 0.06, lz + 0.14), (lx, ly - 0.42, lz + 0.15))


def build_weapon_vickers_k(station_id: str, parent: bpy.types.Object, collection: bpy.types.Collection,
                           *, barrel_length: float = 0.64, location: Vec3 = (0.0, 0.0, 0.0)) -> dict:
    """RAF .303 Vickers K (VGO) with iconic 97-rd top pan drum (`MagazineDrum_<id>`)."""
    lx, ly, lz = location
    mb = MeshBuilder()
    mb.box((lx, ly - 0.06, lz), (0.066, 0.34, 0.088), "gunmetal_blued", bevel=0.005)
    mb.cyl((lx - 0.048, ly - 0.27, lz - 0.01), (lx + 0.048, ly - 0.27, lz - 0.01), 0.013, 0.013, "rubber_grip", segs=12)
    for sx in (-0.045, 0.045):
        mb.cyl((lx + sx, ly - 0.21, lz - 0.01), (lx + sx, ly - 0.27, lz - 0.01), 0.009, 0.009, "steel_machined", segs=8)
    mb.box((lx, ly - 0.06, lz - 0.072), (0.056, 0.095, 0.055), "canvas_olive", bevel=0.005)
    body = mb.finish(f"Weapon_{station_id}_VickersK", parent, collection)
    dm = MeshBuilder()
    dm.cyl((0.0, 0.0, 0.0), (0.0, 0.0, 0.036), 0.118, 0.114, "gunmetal_parkerized", segs=26)
    dm.cyl((0.0, 0.0, 0.036), (0.0, 0.0, 0.052), 0.034, 0.030, "steel_machined", segs=16)
    dm.ring((0.0, 0.0, 0.018), (0.0, 0.0, 1.0), 0.119, 0.005, "gunmetal_blued", segs=24, tube_segs=6)
    mag = dm.finish(f"MagazineDrum_{station_id}", parent, collection, location=(lx, ly - 0.01, lz + 0.048))
    handle = _add_charging_handle(station_id, (lx + 0.036, ly - 0.11, lz + 0.01), 1.0, parent, collection)
    r, m = _build_barrel_recoil(station_id, 0, (lx, ly + 0.11, lz + 0.005), barrel_length, parent, collection,
                                jacket_len=min(0.30, barrel_length * 0.48), r_jacket=0.026, r_barrel=0.012,
                                flash_len=0.08, flash_r=0.020, jacket_style="fins", has_gas_tube=True)
    return _weapon_result(body, [r], [m], (lx, ly + 0.14, lz + 0.145), (lx, ly - 0.44, lz + 0.150), mag=mag, handle=handle)


def build_weapon_mg15(station_id: str, parent: bpy.types.Object, collection: bpy.types.Collection,
                      *, barrel_length: float = 0.60, location: Vec3 = (0.0, 0.0, 0.0)) -> dict:
    """Luftwaffe 7.92 mm MG 15 with iconic twin 75-rd Doppeltrommel saddle drum."""
    lx, ly, lz = location
    mb = MeshBuilder()
    mb.cyl((lx, ly - 0.22, lz), (lx, ly + 0.12, lz), 0.028, 0.028, "gunmetal_blued", segs=16)
    mb.cyl((lx, ly - 0.16, lz - 0.02), (lx, ly - 0.20, lz - 0.12), 0.015, 0.013, "rubber_grip", segs=10)
    mb.cyl((lx, ly - 0.22, lz), (lx, ly - 0.36, lz - 0.02), 0.012, 0.010, "steel_machined", segs=10)
    mb.box((lx, ly - 0.36, lz - 0.03), (0.032, 0.035, 0.095), "leather_brown", bevel=0.006)
    mb.box((lx, ly - 0.03, lz - 0.105), (0.072, 0.12, 0.13), "canvas_olive", bevel=0.014)
    body = mb.finish(f"Weapon_{station_id}_MG15", parent, collection)
    dm = MeshBuilder()
    dm.box((0.0, 0.0, 0.012), (0.14, 0.068, 0.030), "gunmetal_parkerized", bevel=0.004)
    for sx in (-0.092, 0.092):
        dm.cyl((sx, -0.036, -0.006), (sx, 0.036, -0.006), 0.066, 0.066, "gunmetal_blued", segs=20)
        dm.cyl((sx, -0.044, -0.006), (sx, 0.044, -0.006), 0.022, 0.022, "steel_machined", segs=12)
    mag = dm.finish(f"MagazineDrum_{station_id}", parent, collection, location=(lx, ly - 0.02, lz + 0.032))
    handle = _add_charging_handle(station_id, (lx + 0.030, ly - 0.10, lz + 0.008), 1.0, parent, collection)
    r, m = _build_barrel_recoil(station_id, 0, (lx, ly + 0.12, lz), barrel_length, parent, collection,
                                jacket_len=min(0.42, barrel_length * 0.72), r_jacket=0.025, r_barrel=0.011,
                                flash_len=0.075, flash_r=0.022, jacket_style="perforated")
    return _weapon_result(body, [r], [m], (lx, ly + 0.08, lz + 0.125), (lx, ly - 0.44, lz + 0.130), mag=mag, handle=handle)


def _add_mg81_receiver(mb: MeshBuilder, x: float, y: float, z: float, belt_side: float) -> None:
    mb.box((x, y, z), (0.056, 0.28, 0.074), "gunmetal_parkerized", bevel=0.004)
    mb.box((x, y + 0.02, z + 0.042), (0.048, 0.20, 0.014), "gunmetal_blued", bevel=0.002)
    mb.brass_belt([(x + belt_side * 0.10, y - 0.02, z - 0.02), (x + belt_side * 0.032, y + 0.01, z + 0.005)], cart_len=0.068, cart_r=0.005, count=4)


def build_weapon_mg81_single(station_id: str, parent: bpy.types.Object, collection: bpy.types.Collection,
                             *, barrel_length: float = 0.48, location: Vec3 = (0.0, 0.0, 0.0)) -> dict:
    """Compact stamped Luftwaffe 7.92 mm MG 81 with conical flash hider & belt feed."""
    lx, ly, lz = location
    mb = MeshBuilder()
    _add_mg81_receiver(mb, lx, ly - 0.04, lz, -1.0)
    mb.cyl((lx, ly - 0.15, lz - 0.02), (lx, ly - 0.19, lz - 0.11), 0.014, 0.012, "rubber_grip", segs=10)
    mb.box((lx - 0.13, ly - 0.05, lz - 0.05), (0.085, 0.18, 0.13), "rlm66_dark_grey", bevel=0.004)
    body = mb.finish(f"Weapon_{station_id}_MG81", parent, collection)
    handle = _add_charging_handle(station_id, (lx + 0.030, ly - 0.08, lz + 0.01), 1.0, parent, collection)
    r, m = _build_barrel_recoil(station_id, 0, (lx, ly + 0.10, lz + 0.004), barrel_length, parent, collection,
                                jacket_len=min(0.20, barrel_length * 0.44), r_jacket=0.019, r_barrel=0.0105, flash_len=0.095, flash_r=0.026, jacket_style="shroud")
    return _weapon_result(body, [r], [m], (lx, ly + 0.04, lz + 0.11), (lx, ly - 0.42, lz + 0.115), handle=handle)


def build_weapon_mg81z_twin(station_id: str, parent: bpy.types.Object, collection: bpy.types.Collection,
                            *, barrel_spacing: float = 0.115, barrel_length: float = 0.48, location: Vec3 = (0.0, 0.0, 0.0)) -> dict:
    """Twin-coupled Luftwaffe 7.92 mm MG 81Z (Zwilling) with twin yoke & conical hiders."""
    lx, ly, lz = location
    half = barrel_spacing * 0.5
    mb = MeshBuilder()
    _add_mg81_receiver(mb, lx - half, ly - 0.04, lz, -1.0)
    _add_mg81_receiver(mb, lx + half, ly - 0.04, lz, 1.0)
    mb.box((lx, ly - 0.02, lz - 0.048), (barrel_spacing + 0.09, 0.16, 0.022), "rlm66_dark_grey", bevel=0.004)
    mb.box((lx, ly - 0.19, lz - 0.01), (barrel_spacing + 0.05, 0.028, 0.036), "steel_machined", bevel=0.003)
    for sx in (-0.068, 0.068):
        mb.cyl((lx + sx, ly - 0.21, lz - 0.09), (lx + sx, ly - 0.21, lz + 0.01), 0.013, 0.013, "rubber_grip", segs=10)
    body = mb.finish(f"Weapon_{station_id}_MG81Z", parent, collection)
    pairs = [_build_barrel_recoil(station_id, i, (lx + sx, ly + 0.10, lz + 0.004), barrel_length, parent, collection,
                                  jacket_len=min(0.20, barrel_length * 0.44), r_jacket=0.019, r_barrel=0.0105, flash_len=0.095, flash_r=0.025, jacket_style="shroud")
             for i, sx in enumerate((-half, half))]
    return _weapon_result(body, [p[0] for p in pairs], [p[1] for p in pairs], (lx, ly + 0.05, lz + 0.115), (lx, ly - 0.42, lz + 0.120))


def build_weapon_mg131(station_id: str, parent: bpy.types.Object, collection: bpy.types.Collection,
                       *, barrel_length: float = 0.56, location: Vec3 = (0.0, 0.0, 0.0)) -> dict:
    """Heavy Luftwaffe 13 mm MG 131 with electric-primed receiver, heavy jacket & chute."""
    lx, ly, lz = location
    mb = MeshBuilder()
    mb.box((lx, ly - 0.06, lz), (0.088, 0.36, 0.115), "gunmetal_parkerized", bevel=0.006)
    mb.cyl((lx + 0.056, ly - 0.04, lz + 0.02), (lx + 0.056, ly + 0.07, lz + 0.02), 0.020, 0.020, "rlm66_dark_grey", segs=12)
    mb.brass_belt([(lx - 0.13, ly - 0.02, lz - 0.02), (lx - 0.046, ly, lz + 0.01)], cart_len=0.095, cart_r=0.007, count=5)
    for sx in (-0.062, 0.062):
        mb.cyl((lx + sx, ly - 0.25, lz - 0.055), (lx + sx, ly - 0.25, lz + 0.045), 0.014, 0.014, "rubber_grip", segs=12)
        mb.cyl((lx, ly - 0.23, lz), (lx + sx, ly - 0.25, lz), 0.010, 0.010, "steel_machined", segs=8)
    body = mb.finish(f"Weapon_{station_id}_MG131", parent, collection)
    handle = _add_charging_handle(station_id, (lx + 0.046, ly - 0.10, lz + 0.015), 1.0, parent, collection)
    r, m = _build_barrel_recoil(station_id, 0, (lx, ly + 0.12, lz + 0.008), barrel_length, parent, collection,
                                jacket_len=min(0.32, barrel_length * 0.58), r_jacket=0.029, r_barrel=0.015, flash_len=0.09, flash_r=0.028, jacket_style="perforated")
    return _weapon_result(body, [r], [m], (lx, ly + 0.05, lz + 0.13), (lx, ly - 0.44, lz + 0.135), handle=handle)


def build_weapon_mgff(station_id: str, parent: bpy.types.Object, collection: bpy.types.Collection,
                      *, barrel_length: float = 0.78, location: Vec3 = (0.0, 0.0, 0.0)) -> dict:
    """Luftwaffe 20 mm MG FF/M nose cannon with heavy recoil shroud & 30-rd bottom drum."""
    lx, ly, lz = location
    mb = MeshBuilder()
    mb.box((lx, ly - 0.08, lz), (0.096, 0.42, 0.125), "gunmetal_blued", bevel=0.007)
    mb.cyl((lx, ly - 0.29, lz + 0.01), (lx, ly - 0.37, lz + 0.01), 0.026, 0.022, "steel_machined", segs=14)
    for sx in (-0.072, 0.072):
        mb.cyl((lx + sx, ly - 0.34, lz - 0.07), (lx + sx, ly - 0.34, lz + 0.03), 0.015, 0.015, "rubber_grip", segs=12)
        mb.cyl((lx, ly - 0.32, lz - 0.01), (lx + sx, ly - 0.34, lz - 0.01), 0.011, 0.011, "steel_machined", segs=8)
    body = mb.finish(f"Weapon_{station_id}_MGFF", parent, collection)
    dm = MeshBuilder()
    dm.cyl((-0.032, 0.0, -0.095), (0.032, 0.0, -0.095), 0.095, 0.095, "gunmetal_parkerized", segs=22)
    dm.box((0.0, 0.0, -0.025), (0.056, 0.082, 0.075), "gunmetal_blued", bevel=0.004)
    dm.cyl((-0.038, 0.0, -0.095), (0.038, 0.0, -0.095), 0.028, 0.028, "steel_machined", segs=14)
    mag = dm.finish(f"MagazineDrum_{station_id}", parent, collection, location=(lx, ly - 0.02, lz - 0.055))
    handle = _add_charging_handle(station_id, (lx + 0.052, ly - 0.12, lz + 0.015), 1.0, parent, collection)
    r, m = _build_barrel_recoil(station_id, 0, (lx, ly + 0.13, lz + 0.01), barrel_length, parent, collection,
                                jacket_len=min(0.30, barrel_length * 0.40), r_jacket=0.036, r_barrel=0.019, flash_len=0.09, flash_r=0.030, jacket_style="shroud")
    return _weapon_result(body, [r], [m], (lx, ly + 0.06, lz + 0.145), (lx, ly - 0.50, lz + 0.150), mag=mag, handle=handle)


# ---------------------------------------------------------------------------
# 6 Physical & Collimated 3D Sight Builders (aligned strictly to EyeAds_<id>)
# ---------------------------------------------------------------------------


def _place_eye_ads(sid: str, sight_origin: Vec3, eye_offset_y: float, parent: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    return create_empty(f"EyeAds_{sid}", (sight_origin[0], sight_origin[1] + eye_offset_y, sight_origin[2]), parent, col, display_size=0.07)


def _add_combiner_quad(sid: str, sx: float, sy: float, sz: float, hw: float, hh: float, tilt_deg: float,
                       parent: bpy.types.Object, col: bpy.types.Collection, frame_mb: MeshBuilder) -> bpy.types.Object:
    rad = math.radians(tilt_deg)
    dy, dz = hh * math.cos(rad), hh * math.sin(rad)
    bl, br = (sx - hw, sy - dy, sz - dz), (sx + hw, sy - dy, sz - dz)
    tr, tl = (sx + hw, sy + dy, sz + dz), (sx - hw, sy + dy, sz + dz)
    cm = MeshBuilder()
    cm.quad_face([bl, br, tr, tl], "sight_combiner_glass", double_sided=True, uvs=[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)])
    combiner = cm.finish(f"SightCombiner_{sid}", parent, col, smooth=False, preserve_uvs=True)
    for side in (-1, 1):
        ev, ef = corner_ear(bl, br, tl, side, 0.0034, 0.0035, 0.0045, 0.008, 0.015, 0.004, 0.002, 0.002)
        frame_mb.raw_mesh(ev, ef, "gunmetal_parkerized")
    frame_mb.cyl(bl, br, 0.0032, 0.0032, "steel_machined", segs=10)
    return combiner


def build_sight_spider(station_id: str, parent: bpy.types.Object, collection: bpy.types.Collection,
                       *, sight_origin: Vec3 = (0.0, 0.06, 0.14), eye_offset_y: float = -0.26) -> dict:
    """US .50 concentric deflection spider wire ring + front bead post (open central ring)."""
    sx, sy, sz = sight_origin
    mb = MeshBuilder()
    ry = sy + 0.14
    mb.ring((sx, ry, sz), (0.0, 1.0, 0.0), 0.048, 0.0014, "steel_machined", segs=28, tube_segs=6)
    mb.ring((sx, ry, sz), (0.0, 1.0, 0.0), 0.024, 0.0011, "steel_machined", segs=24, tube_segs=6)
    for ang_d in (45, 135, 225, 315):
        ca, sa = math.cos(math.radians(ang_d)), math.sin(math.radians(ang_d))
        mb.cyl((sx + ca * 0.024, ry, sz + sa * 0.024), (sx + ca * 0.048, ry, sz + sa * 0.048), 0.0010, 0.0010, "steel_machined", segs=6)
    mb.cyl((sx, ry, sz - 0.048), (sx, ry, sz - 0.088), 0.004, 0.005, "gunmetal_parkerized", segs=8)
    by = sy + 0.42
    mb.cyl((sx, by, sz - 0.075), (sx, by, sz - 0.008), 0.003, 0.0018, "gunmetal_blued", segs=8)
    mb.cyl((sx, by, sz - 0.008), (sx, by, sz - 0.0045), 0.0024, 0.0024, "brass_casings", segs=8)
    return {"sight": mb.finish(f"Sight_{station_id}_Spider", parent, collection),
            "eye_ads": _place_eye_ads(station_id, sight_origin, eye_offset_y, parent, collection), "combiner": None}


def build_sight_ring_and_bead(station_id: str, parent: bpy.types.Object, collection: bpy.types.Collection,
                              *, sight_origin: Vec3 = (0.0, 0.08, 0.13), eye_offset_y: float = -0.26) -> dict:
    """Concentric wire ring (Kreiskorn / Norman) + forward bead post (open center)."""
    sx, sy, sz = sight_origin
    mb = MeshBuilder()
    ry = sy + 0.16
    mb.ring((sx, ry, sz), (0.0, 1.0, 0.0), 0.042, 0.0015, "gunmetal_blued", segs=26, tube_segs=6)
    mb.ring((sx, ry, sz), (0.0, 1.0, 0.0), 0.018, 0.0011, "gunmetal_blued", segs=22, tube_segs=6)
    for ang_d in (45, 135, 225, 315):
        ca, sa = math.cos(math.radians(ang_d)), math.sin(math.radians(ang_d))
        mb.cyl((sx + ca * 0.018, ry, sz + sa * 0.018), (sx + ca * 0.042, ry, sz + sa * 0.042), 0.0010, 0.0010, "steel_machined", segs=6)
    mb.cyl((sx, ry, sz - 0.042), (sx, ry, sz - 0.082), 0.004, 0.005, "gunmetal_parkerized", segs=8)
    mb.ring((sx, sy - 0.04, sz), (0.0, 1.0, 0.0), 0.016, 0.0016, "gunmetal_blued", segs=18, tube_segs=6)
    mb.cyl((sx, sy - 0.04, sz - 0.017), (sx, sy - 0.04, sz - 0.068), 0.0035, 0.004, "gunmetal_parkerized", segs=8)
    mb.cyl((sx, sy + 0.36, sz - 0.065), (sx, sy + 0.36, sz - 0.005), 0.0025, 0.0015, "steel_machined", segs=8)
    return {"sight": mb.finish(f"Sight_{station_id}_RingBead", parent, collection),
            "eye_ads": _place_eye_ads(station_id, sight_origin, eye_offset_y, parent, collection), "combiner": None}


def build_sight_weathervane(station_id: str, parent: bpy.types.Object, collection: bpy.types.Collection,
                            *, sight_origin: Vec3 = (0.0, 0.08, 0.13), eye_offset_y: float = -0.26) -> dict:
    """Airspeed-balanced weathervane ring sight with starboard slipstream vane."""
    sx, sy, sz = sight_origin
    mb = MeshBuilder()
    ry = sy + 0.18
    mb.ring((sx, ry, sz), (0.0, 1.0, 0.0), 0.040, 0.0014, "steel_machined", segs=24, tube_segs=6)
    mb.ring((sx, ry, sz), (0.0, 1.0, 0.0), 0.016, 0.0010, "steel_machined", segs=20, tube_segs=6)
    mb.cyl((sx + 0.040, ry, sz), (sx + 0.085, ry, sz), 0.0025, 0.0025, "steel_machined", segs=8)
    mb.cyl((sx + 0.085, ry - 0.06, sz), (sx + 0.085, ry + 0.02, sz), 0.003, 0.003, "brass_casings", segs=8)
    mb.box((sx + 0.085, ry - 0.065, sz), (0.0025, 0.055, 0.038), "aluminum_bare")
    mb.cyl((sx + 0.055, ry, sz - 0.002), (sx + 0.055, ry, sz - 0.085), 0.004, 0.005, "gunmetal_parkerized", segs=8)
    return {"sight": mb.finish(f"Sight_{station_id}_Weathervane", parent, collection),
            "eye_ads": _place_eye_ads(station_id, sight_origin, eye_offset_y, parent, collection), "combiner": None}


def build_sight_iron_post(station_id: str, parent: bpy.types.Object, collection: bpy.types.Collection,
                          *, sight_origin: Vec3 = (0.0, 0.06, 0.12), eye_offset_y: float = -0.25) -> dict:
    """Open iron rear aperture notch + hooded front post (open boreline)."""
    sx, sy, sz = sight_origin
    mb = MeshBuilder()
    mb.box((sx, sy - 0.02, sz - 0.026), (0.028, 0.012, 0.036), "gunmetal_parkerized", bevel=0.002)
    for ox in (-0.010, 0.010):
        mb.box((sx + ox, sy - 0.02, sz - 0.002), (0.005, 0.010, 0.016), "gunmetal_blued")
    fy = sy + 0.38
    mb.ring((sx, fy, sz), (0.0, 1.0, 0.0), 0.018, 0.0020, "gunmetal_blued", segs=20, tube_segs=6)
    mb.cyl((sx, fy, sz - 0.018), (sx, fy, sz - 0.0045), 0.0022, 0.0014, "steel_machined", segs=8)
    mb.cyl((sx, fy, sz - 0.018), (sx, fy, sz - 0.062), 0.004, 0.0045, "gunmetal_parkerized", segs=8)
    return {"sight": mb.finish(f"Sight_{station_id}_IronPost", parent, collection),
            "eye_ads": _place_eye_ads(station_id, sight_origin, eye_offset_y, parent, collection), "combiner": None}


def build_sight_reflector_fixed(station_id: str, parent: bpy.types.Object, collection: bpy.types.Collection,
                                *, variant: str = "n6a", sight_origin: Vec3 = (0.0, 0.06, 0.14),
                                eye_offset_y: float = -0.25) -> dict:
    """Fixed collimated reflector (N-6A, N-8, Mk II/III, Revi) + `SightCombiner_<id>`."""
    sx, sy, sz = sight_origin
    mb = MeshBuilder()
    bz = sz - 0.064
    if "revi" in variant.lower():
        mb.box((sx, sy + 0.006, bz), (0.064, 0.072, 0.044), "rlm66_dark_grey", bevel=0.004)
    else:
        mb.cyl((sx, sy - 0.042, bz), (sx, sy + 0.042, bz), 0.025, 0.025, "gunmetal_parkerized", segs=18)
    mb.cyl((sx, sy, bz + 0.018), (sx, sy, bz + 0.032), 0.022, 0.020, "steel_machined", segs=18)
    mb.cyl((sx + 0.028, sy - 0.01, bz), (sx + 0.042, sy - 0.01, bz), 0.009, 0.009, "brass_casings", segs=12)
    mb.box((sx, sy + 0.012, bz - 0.032), (0.052, 0.056, 0.020), "gunmetal_blued", bevel=0.003)
    combiner = _add_combiner_quad(station_id, sx, sy, sz, 0.038, 0.030, 45.0, parent, collection, mb)
    return {"sight": mb.finish(f"Sight_{station_id}_Reflector_{variant}", parent, collection),
            "eye_ads": _place_eye_ads(station_id, sight_origin, eye_offset_y, parent, collection), "combiner": combiner}


def build_sight_computing_gyro(station_id: str, parent: bpy.types.Object, collection: bpy.types.Collection,
                               *, variant: str = "sperry_k3", sight_origin: Vec3 = (0.0, 0.05, 0.14),
                               eye_offset_y: float = -0.25) -> dict:
    """Sperry K-3 / K-4 computing turret gyro sight w/ wingspan dial, range drum & combiner."""
    sx, sy, sz = sight_origin
    mb = MeshBuilder()
    bz = sz - 0.072
    mb.box((sx, sy + 0.008, bz), (0.088, 0.105, 0.068), "gunmetal_parkerized", bevel=0.006)
    mb.cyl((sx, sy, bz + 0.032), (sx, sy, bz + 0.044), 0.026, 0.024, "steel_machined", segs=18)
    mb.cyl((sx - 0.044, sy - 0.005, bz), (sx - 0.068, sy - 0.005, bz), 0.024, 0.024, "brass_casings", segs=16)
    mb.cyl((sx + 0.044, sy - 0.005, bz), (sx + 0.062, sy - 0.005, bz), 0.015, 0.015, "steel_machined", segs=14)
    mb.tube([(sx - 0.055, sy - 0.01, bz + 0.02), (sx - 0.062, sy - 0.04, sz + 0.058),
             (sx + 0.062, sy - 0.04, sz + 0.058), (sx + 0.055, sy - 0.01, bz + 0.02)], 0.005, "steel_machined", segs=8)
    mb.cyl((sx - 0.048, sy - 0.048, sz + 0.060), (sx + 0.048, sy - 0.048, sz + 0.060), 0.015, 0.015, "leather_brown", segs=12)
    combiner = _add_combiner_quad(station_id, sx, sy, sz, 0.046, 0.034, 45.0, parent, collection, mb)
    return {"sight": mb.finish(f"Sight_{station_id}_Gyro_{variant}", parent, collection),
            "eye_ads": _place_eye_ads(station_id, sight_origin, eye_offset_y, parent, collection), "combiner": combiner}


# ---------------------------------------------------------------------------
# 9 Powered Turret Enclosures + 4 Flexible Compartment Bays (inward normals!)
# ---------------------------------------------------------------------------


def _dome_rings(r_base: float, z0: float, height: float, *, n_rings: int = 4, segs: int = 18,
                start_deg: float = -180.0, end_deg: float = 180.0) -> list[list[Vec3]]:
    full = (end_deg - start_deg) >= 359.0
    rings = []
    for i in range(n_rings + 1):
        phi = (math.pi * 0.47) * (i / n_rings)
        r = max(0.07, r_base * math.cos(phi))
        z = z0 + height * math.sin(phi)
        rings.append([
            (r * math.sin(math.radians(start_deg + (end_deg - start_deg) * (j / segs if full else j / max(1, segs - 1)))),
             r * math.cos(math.radians(start_deg + (end_deg - start_deg) * (j / segs if full else j / max(1, segs - 1)))), z)
            for j in range(segs)
        ])
    return rings


def _build_powered_cupola(
    name: str, parent: bpy.types.Object, collection: bpy.types.Collection, *,
    paint: str, r_base: float, z_floor: float, z_ring: float, dome_h: float,
    rib_angles_deg: Sequence[float], eye_ref: Vec3, open_front_half_deg: float = 0.0,
    seat_parent: bpy.types.Object | None, armor_back: bool = False, glazed_sill_half_deg: float = 0.0,
) -> bpy.types.Object:
    """``seat_parent``: TurretPitch, as the eye swings with the gun and sinks behind a fixed seat (None: no seat).
    ``glazed_sill_half_deg``: glazing below the ring to each side of the guns, for a turret that aims down."""
    mb = MeshBuilder(default_double_sided=True)
    skirt = [[(r_base * math.sin(2.0 * math.pi * k / 20), r_base * math.cos(2.0 * math.pi * k / 20), z) for k in range(20)]
             for z in (z_floor, z_ring)]
    mb.inward_shell(skirt, paint, eye_ref, closed_ring=True, cap_lo=True)
    if glazed_sill_half_deg > 0.0:
        for f in mb.bm.faces:
            if abs(f.normal.z) < 0.5 and abs(math.degrees(math.atan2(*f.calc_center_median().xy))) < glazed_sill_half_deg:
                f.material_index = mb.mat_idx("perspex_clear", double_sided=True)
        for a in map(math.radians, (-54.0, -18.0, 18.0, 54.0)):
            mb.tube([(r_base * 0.985 * math.sin(a), r_base * 0.985 * math.cos(a), z) for z in (z_floor, z_ring)], 0.010, paint, segs=6)
    mb.ring((0.0, 0.0, z_ring), (0.0, 0.0, 1.0), r_base - 0.015, 0.022, "steel_machined", segs=24, tube_segs=8)
    if open_front_half_deg > 1.0:
        mb.inward_shell(_dome_rings(r_base - 0.008, z_ring, dome_h, segs=18, start_deg=open_front_half_deg, end_deg=360.0 - open_front_half_deg),
                        "perspex_clear", eye_ref, closed_ring=False)
    else:
        mb.inward_shell(_dome_rings(r_base - 0.008, z_ring, dome_h, segs=20), "perspex_clear", eye_ref, closed_ring=True, cap_hi=True)
    for ang_d in rib_angles_deg:
        a = math.radians(ang_d)
        pts = [(r_base * 0.96 * math.cos(math.pi * 0.45 * t) * math.sin(a),
                r_base * 0.96 * math.cos(math.pi * 0.45 * t) * math.cos(a),
                z_ring + dome_h * math.sin(math.pi * 0.45 * t)) for t in (0.0, 0.25, 0.5, 0.75, 1.0)]
        mb.tube(pts, 0.012, paint, segs=8)
    for sx in (-1.0, 1.0):
        mb.box((sx * (r_base * 0.62), -0.04, z_ring - 0.14), (0.14, 0.28, 0.20), "aluminum_bare", bevel=0.005)
    if seat_parent:
        seat = MeshBuilder(default_double_sided=True)
        seat.box((0.0, -r_base * 0.48, z_floor + 0.14), (0.34, 0.26, 0.035), "leather_brown", bevel=0.006)
        seat.box((0.0, -r_base * 0.64, z_floor + 0.34), (0.32, 0.035, 0.34), paint if armor_back else "canvas_olive", bevel=0.005)
        seat.finish(name.replace("TurretInterior_", "TurretSeat_", 1), seat_parent, collection)
    mb.cyl((r_base * 0.74, -0.18, z_floor + 0.16), (r_base * 0.74, -0.18, z_floor + 0.32), 0.055, 0.055, "gunmetal_parkerized", segs=14)
    mb.box((-r_base * 0.72, -0.14, z_ring - 0.10), (0.06, 0.12, 0.12), "rlm66_dark_grey", bevel=0.003)
    return mb.finish(name, parent, collection, eye_ref=eye_ref)


_CUPOLA_PRESETS: dict[str, dict] = {
    "SperryTop":    dict(r_base=0.52, z_floor=-0.46, z_ring=-0.02, dome_h=0.46, rib_angles_deg=(-135, -72, -26, 26, 72, 135), eye_ref=(0.0, -0.22, 0.16)),
    "BendixChin":   dict(r_base=0.46, z_floor=-0.38, z_ring=-0.04, dome_h=0.38, rib_angles_deg=(-140, -65, -28, 28, 65, 140), eye_ref=(0.0, -0.24, 0.14)),
    "Martin250CE":  dict(r_base=0.50, z_floor=-0.48, z_ring=-0.02, dome_h=0.44, rib_angles_deg=(-145, -75, -24, 24, 75, 145), eye_ref=(0.0, -0.22, 0.16)),
    "CheyenneTail": dict(r_base=0.54, z_floor=-0.42, z_ring=-0.04, dome_h=0.42, rib_angles_deg=(-130, -68, -32, 32, 68, 130), eye_ref=(0.0, -0.26, 0.15), armor_back=True),
    "FNTwin":       dict(r_base=0.48, z_floor=-0.46, z_ring=-0.04, dome_h=0.48, rib_angles_deg=(-140, -82, -26, 26, 82, 140), eye_ref=(0.0, -0.22, 0.16)),
    "FN20Quad":     dict(r_base=0.54, z_floor=-0.48, z_ring=-0.06, dome_h=0.52, rib_angles_deg=(-145, -88, -28, 28, 88, 145), eye_ref=(0.0, -0.24, 0.16), armor_back=True),
    "BPQuad":       dict(r_base=0.53, z_floor=-0.48, z_ring=-0.05, dome_h=0.49, rib_angles_deg=(-135, -78, -30, 30, 78, 135), eye_ref=(0.0, -0.24, 0.16), armor_back=True),
    "DL131Hood":    dict(r_base=0.47, z_floor=-0.40, z_ring=-0.02, dome_h=0.42, rib_angles_deg=(-150, -84, -34, 34, 84, 150), eye_ref=(0.0, -0.24, 0.15)),
}


def build_turret_sperry_top(station_id: str, parent_yaw: bpy.types.Object, collection: bpy.types.Collection, *, seat_parent: bpy.types.Object, paint: str = "ana611_interior_green") -> bpy.types.Object:
    return _build_powered_cupola(f"TurretInterior_{station_id}_SperryTop", parent_yaw, collection, paint=paint, seat_parent=seat_parent, **_CUPOLA_PRESETS["SperryTop"])

def build_turret_bendix_chin(station_id: str, parent_yaw: bpy.types.Object, collection: bpy.types.Collection, *, paint: str = "ana611_interior_green") -> bpy.types.Object:
    return _build_powered_cupola(f"TurretInterior_{station_id}_BendixChin", parent_yaw, collection, paint=paint, seat_parent=None, **_CUPOLA_PRESETS["BendixChin"])

def build_turret_martin_250ce(station_id: str, parent_yaw: bpy.types.Object, collection: bpy.types.Collection, *, seat_parent: bpy.types.Object, paint: str = "ana611_interior_green") -> bpy.types.Object:
    return _build_powered_cupola(f"TurretInterior_{station_id}_Martin250CE", parent_yaw, collection, paint=paint, seat_parent=seat_parent, **_CUPOLA_PRESETS["Martin250CE"])

def build_turret_cheyenne_tail(station_id: str, parent_yaw: bpy.types.Object, collection: bpy.types.Collection, *, seat_parent: bpy.types.Object, paint: str = "ana611_interior_green") -> bpy.types.Object:
    return _build_powered_cupola(f"TurretInterior_{station_id}_CheyenneTail", parent_yaw, collection, paint=paint, seat_parent=seat_parent, glazed_sill_half_deg=60.0, **_CUPOLA_PRESETS["CheyenneTail"])

def build_turret_fn_twin(station_id: str, parent_yaw: bpy.types.Object, collection: bpy.types.Collection, *, seat_parent: bpy.types.Object, paint: str = "raf_grey_green", glazed_sill_half_deg: float = 0.0) -> bpy.types.Object:
    return _build_powered_cupola(f"TurretInterior_{station_id}_FNTwin", parent_yaw, collection, paint=paint, seat_parent=seat_parent, glazed_sill_half_deg=glazed_sill_half_deg, **_CUPOLA_PRESETS["FNTwin"])

def build_turret_fn20_quad(station_id: str, parent_yaw: bpy.types.Object, collection: bpy.types.Collection, *, seat_parent: bpy.types.Object, paint: str = "raf_grey_green", night_ops_cutout: bool = True) -> bpy.types.Object:
    return _build_powered_cupola(f"TurretInterior_{station_id}_FN20Quad", parent_yaw, collection, paint=paint, seat_parent=seat_parent, glazed_sill_half_deg=60.0, open_front_half_deg=22.0 if night_ops_cutout else 0.0, **_CUPOLA_PRESETS["FN20Quad"])

def build_turret_bp_quad(station_id: str, parent_yaw: bpy.types.Object, collection: bpy.types.Collection, *, seat_parent: bpy.types.Object, paint: str = "raf_grey_green") -> bpy.types.Object:
    return _build_powered_cupola(f"TurretInterior_{station_id}_BPQuad", parent_yaw, collection, paint=paint, seat_parent=seat_parent, **_CUPOLA_PRESETS["BPQuad"])

def build_turret_dl131_hood(station_id: str, parent_yaw: bpy.types.Object, collection: bpy.types.Collection, *, seat_parent: bpy.types.Object, paint: str = "rlm66_dark_grey") -> bpy.types.Object:
    return _build_powered_cupola(f"TurretInterior_{station_id}_DL131Hood", parent_yaw, collection, paint=paint, seat_parent=seat_parent, **_CUPOLA_PRESETS["DL131Hood"])

def build_turret_sperry_ball(station_id: str, parent_yaw: bpy.types.Object, parent_pitch: bpy.types.Object,
                             collection: bpy.types.Collection, *, paint: str = "aluminum_bare") -> dict[str, bpy.types.Object]:
    """Sperry A-2 ball turret: azimuth hanger yoke + full inward-facing cast aluminum sphere."""
    ym = MeshBuilder(default_double_sided=True)
    ym.ring((0.0, 0.0, 0.56), (0.0, 0.0, 1.0), 0.44, 0.024, "steel_machined", segs=24, tube_segs=8)
    for sx in (-0.54, 0.54):
        ym.cyl((sx, 0.0, 0.0), (sx * 0.82, 0.0, 0.56), 0.026, 0.026, "aluminum_bare", segs=12)
    yoke = ym.finish(f"TurretYoke_{station_id}_SperryBall", parent_yaw, collection)
    eye_ref, bm, r = (0.0, -0.26, 0.12), MeshBuilder(default_double_sided=True), 0.52
    lat_rings = [[(r * math.cos(math.radians(-78 + 156 * i / 8)) * math.sin(math.radians(32 + 296 * j / 16)),
                   r * math.cos(math.radians(-78 + 156 * i / 8)) * math.cos(math.radians(32 + 296 * j / 16)),
                   r * math.sin(math.radians(-78 + 156 * i / 8))) for j in range(17)] for i in range(9)]
    bm.inward_shell(lat_rings, paint, eye_ref, closed_ring=False)
    bm.quad_face([(-0.24, 0.44, -0.14), (0.24, 0.44, -0.14), (0.24, 0.40, 0.30), (-0.24, 0.40, 0.30)], "perspex_clear", double_sided=True)
    bm.quad_face([(-0.18, 0.34, -0.36), (0.18, 0.34, -0.36), (0.18, 0.12, -0.44), (-0.18, 0.12, -0.44)], "perspex_clear", double_sided=True)
    for sx in (-0.22, 0.22):
        bm.box((sx, 0.18, -0.30), (0.12, 0.16, 0.022), "steel_machined", bevel=0.003)
    bm.box((0.0, -0.36, -0.10), (0.36, 0.04, 0.42), "leather_brown", bevel=0.008)
    bm.box((-0.36, -0.05, 0.02), (0.06, 0.14, 0.12), "ana611_interior_green", bevel=0.004)
    return {"yoke": yoke, "sphere": bm.finish(f"TurretSphere_{station_id}_SperryBall", parent_pitch, collection, eye_ref=eye_ref)}


def build_waist_window_bay(station_id: str, parent_root: bpy.types.Object, collection: bpy.types.Collection,
                           *, side: int = -1, paint: str = "ana611_interior_green",
                           glazed: bool = False, geodetic: bool = False) -> bpy.types.Object:
    """Flexible waist bay: riveted ribs, stringers, framed open/glazed cutout, grating & K-6 post."""
    s = -1.0 if side < 0 else 1.0
    eye_ref = (-s * 0.35, 0.0, 0.16)
    mb = MeshBuilder(default_double_sided=True)
    wx = s * 0.22
    mb.box((wx, 0.0, -0.44), (0.03, 1.30, 0.48), paint)
    mb.box((wx, 0.0, 0.54), (0.03, 1.30, 0.32), paint)
    for wy in (-0.58, 0.58):
        mb.box((wx, wy, 0.10), (0.03, 0.26, 0.62), paint)
    for wy in (-0.45, 0.45):
        mb.box((wx - s * 0.02, wy, 0.09), (0.05, 0.036, 0.58), "zinc_chromate_yellow", bevel=0.003)
    mb.box((wx - s * 0.02, 0.0, -0.19), (0.055, 0.94, 0.036), "steel_machined", bevel=0.003)
    mb.box((wx - s * 0.02, 0.0, 0.37), (0.055, 0.94, 0.036), "zinc_chromate_yellow", bevel=0.003)
    rib_mat = "geodetic_alloy" if geodetic else "zinc_chromate_yellow"
    for ry in (-0.60, -0.30, 0.30, 0.60):
        mb.tube([(wx - s * 0.03, ry, -0.66), (-s * 0.65, ry, -0.66), (-s * 0.65, ry, 0.68), (wx - s * 0.03, ry, 0.68)], 0.016, rib_mat, segs=6)
    for gx in range(5):
        mb.box((-s * (0.04 + gx * 0.14), 0.0, -0.64), (0.09, 1.24, 0.018), "aluminum_bare", bevel=0.002)
    mb.box((-s * 0.18, -0.44, -0.48), (0.24, 0.34, 0.26), "ana611_interior_green", bevel=0.005)
    mb.cyl((wx - s * 0.06, 0.0, -0.62), (wx - s * 0.06, 0.0, -0.16), 0.022, 0.022, "steel_machined", segs=12)
    if glazed:
        mb.quad_face([(wx, -0.44, -0.18), (wx, 0.44, -0.18), (wx, 0.44, 0.36), (wx, -0.44, 0.36)], "perspex_clear", double_sided=True)
    return mb.finish(f"BayInterior_{station_id}_Waist", parent_root, collection, eye_ref=eye_ref)


def build_glazed_nose_bay(station_id: str, parent_root: bpy.types.Object, collection: bpy.types.Collection,
                          *, paint: str = "ana611_interior_green", geodetic: bool = False) -> bpy.types.Object:
    """Framed Perspex nose greenhouse bay with unobstructed forward/downward view & consoles."""
    eye_ref = (0.0, -0.25, 0.12)
    mb = MeshBuilder(default_double_sided=True)
    stations = ((-0.55, 0.58, 0.54), (0.0, 0.52, 0.48), (0.55, 0.38, 0.36), (0.95, 0.16, 0.16))
    nose_rings = [[(rx * math.cos(2.0 * math.pi * k / 16), y, rz * math.sin(2.0 * math.pi * k / 16)) for k in range(16)] for y, rx, rz in stations]
    mb.inward_shell(nose_rings, "perspex_clear", eye_ref, closed_ring=True, cap_hi=True)
    fmat = "geodetic_alloy" if geodetic else paint
    for ang_d in (-135, -60, -25, 25, 60, 135):
        a = math.radians(ang_d)
        mb.tube([(rx * 0.96 * math.sin(a), y, rz * 0.96 * math.cos(a)) for y, rx, rz in stations], 0.013, fmat, segs=8)
    if geodetic:
        for k in range(4):
            y0, y1 = -0.52 + k * 0.24, -0.28 + k * 0.24
            for sx in (-0.50, 0.50):
                mb.cyl((sx, y0, -0.32), (sx, y1, 0.32), 0.008, 0.008, "geodetic_alloy", segs=6)
                mb.cyl((sx, y0, 0.32), (sx, y1, -0.32), 0.008, 0.008, "geodetic_alloy", segs=6)
    mb.box((0.0, -0.18, -0.44), (0.86, 0.88, 0.032), paint, bevel=0.004)
    mb.box((-0.44, -0.12, -0.22), (0.14, 0.46, 0.24), "rlm66_dark_grey", bevel=0.004)
    mb.box((0.44, -0.12, -0.22), (0.14, 0.46, 0.24), paint, bevel=0.004)
    return mb.finish(f"BayInterior_{station_id}_GlazedNose", parent_root, collection, eye_ref=eye_ref)


def build_ventral_gondola_bay(station_id: str, parent_root: bpy.types.Object, collection: bpy.types.Collection,
                              *, paint: str = "rlm66_dark_grey") -> bpy.types.Object:
    """Luftwaffe Bola / Bodenwanne rear-facing ventral bathtub w/ prone mattress & glazing."""
    eye_ref = (0.0, -0.15, 0.12)
    mb = MeshBuilder(default_double_sided=True)
    trough = [[(0.38 * math.sin(math.radians(-110 + 220 * j / 10)), y,
                -0.28 + 0.32 * (1.0 - math.cos(math.radians(-110 + 220 * j / 10)))) for j in range(11)] for y in (-0.70, -0.20, 0.35)]
    mb.inward_shell(trough, paint, eye_ref, closed_ring=False)
    for sx in (-0.36, 0.36):
        mb.quad_face([(sx, -0.55, 0.04), (sx, 0.25, 0.04), (sx, 0.25, 0.32), (sx, -0.55, 0.32)], "perspex_clear", double_sided=True)
    mb.quad_face([(-0.34, 0.35, -0.12), (0.34, 0.35, -0.12), (0.34, 0.35, 0.34), (-0.34, 0.35, 0.34)], "perspex_clear", double_sided=True)
    mb.box((0.0, -0.45, -0.22), (0.48, 0.72, 0.065), "leather_brown", bevel=0.012)
    mb.box((-0.28, 0.05, -0.12), (0.10, 0.28, 0.14), "rlm02_grau", bevel=0.004)
    return mb.finish(f"BayInterior_{station_id}_VentralGondola", parent_root, collection, eye_ref=eye_ref)


def build_open_dorsal_ring(station_id: str, parent_root: bpy.types.Object, collection: bpy.types.Collection,
                           *, paint: str = "rlm02_grau", corrugated: bool = False) -> bpy.types.Object:
    """Open dorsal gunner ring (Ju 52 B-Stand / B-17 radio hatch) w/ windscreen & skate ring."""
    eye_ref = (0.0, -0.18, 0.18)
    mb = MeshBuilder(default_double_sided=True)
    wmat = "corrugated_alu" if corrugated else paint
    tub = [[(0.48 * math.sin(2.0 * math.pi * k / 20), 0.48 * math.cos(2.0 * math.pi * k / 20), z) for k in range(20)] for z in (-0.48, -0.04)]
    mb.inward_shell(tub, wmat, eye_ref, closed_ring=True, cap_lo=True)
    if corrugated:
        for k in range(20):
            a = 2.0 * math.pi * k / 20
            mb.cyl((0.465 * math.sin(a), 0.465 * math.cos(a), -0.46), (0.465 * math.sin(a), 0.465 * math.cos(a), -0.05), 0.010, 0.010, "corrugated_alu", segs=6)
    mb.ring((0.0, 0.0, -0.03), (0.0, 0.0, 1.0), 0.47, 0.020, "steel_machined", segs=24, tube_segs=8)
    ws = [[(0.45 * math.sin(math.radians(-60 + 120 * j / 8)), 0.45 * math.cos(math.radians(-60 + 120 * j / 8)), z) for j in range(9)] for z in (-0.02, 0.24)]
    mb.inward_shell(ws, "perspex_clear", eye_ref, closed_ring=False)
    mb.box((0.0, -0.16, -0.34), (0.42, 0.24, 0.028), "canvas_olive", bevel=0.005)
    return mb.finish(f"BayInterior_{station_id}_OpenDorsalRing", parent_root, collection, eye_ref=eye_ref)


# ---------------------------------------------------------------------------
# 3D Bombardier Station & Radar Operator Station Builders
# ---------------------------------------------------------------------------


def build_bombardier_station(
    station_id: str, parent_root: bpy.types.Object, collection: bpy.types.Collection,
    *, sight_kind: str = "NordenM9", paint: str | None = None,
    eye_offset: Vec3 = (0.0, -0.30, 0.16), look_dir: Vec3 = (0.0, 0.85, -0.52),
) -> dict[str, bpy.types.Object]:
    """Multi-part 3D bombardier compartment & bombsight (tucked strictly below sightline)."""
    kind_key = sight_kind.strip()
    p_mat = paint or {"NordenM9": "ana611_interior_green", "RafMk14": "raf_grey_green",
                      "RafSabs": "raf_grey_green", "Lotfe7": "rlm66_dark_grey", "GoerzGv219": "rlm02_grau"}.get(kind_key, "ana611_interior_green")
    bay = build_glazed_nose_bay(station_id, parent_root, collection, paint=p_mat)
    ex, ey, ez = eye_offset
    ld = Vector(look_dir).normalized()
    sx, sy = ex, ey + 0.34
    # Exact ray Z at y=sy; anchor bombsight optical head top >= 8 cm BELOW downward sightline!
    ray_z = ez + (ld.z / max(abs(ld.y), 0.25)) * (sy - ey)
    sz = ray_z - 0.26
    mb = MeshBuilder()
    if kind_key == "NordenM9":
        mb.cyl((sx, sy, sz - 0.10), (sx, sy, sz + 0.04), 0.088, 0.078, "gunmetal_parkerized", segs=20)
        mb.box((sx, sy + 0.02, sz + 0.08), (0.13, 0.14, 0.095), "gunmetal_blued", bevel=0.008)
        mb.cyl((sx, sy - 0.04, sz + 0.12), (sx, sy - 0.07, sz + 0.16), 0.024, 0.020, "rubber_grip", segs=14)
        for ox in (-0.082, 0.082):
            mb.cyl((sx + ox, sy + 0.01, sz + 0.07), (sx + ox * 1.32, sy + 0.01, sz + 0.07), 0.028, 0.028, "brass_casings", segs=16)
        mb.box((sx + 0.34, sy - 0.08, sz + 0.06), (0.14, 0.18, 0.12), "ana611_interior_green", bevel=0.005)
        mb.cyl((sx + 0.34, sy - 0.17, sz + 0.08), (sx + 0.34, sy - 0.19, sz + 0.08), 0.012, 0.012, "warning_lamp_red", segs=10)
    elif kind_key in ("RafMk14", "RafSabs"):
        mb.box((sx, sy + 0.04, sz + 0.04), (0.15, 0.15, 0.10), "gunmetal_blued", bevel=0.007)
        mb.cyl((sx, sy + 0.02, sz + 0.09), (sx, sy + 0.02, sz + 0.15), 0.030, 0.026, "steel_machined", segs=16)
        mb.box((sx - 0.36, sy - 0.04, sz + 0.08), (0.14, 0.24, 0.16), "raf_grey_green", bevel=0.005)
        mb.cyl((sx - 0.29, sy - 0.02, sz + 0.12), (sx - 0.26, sy - 0.02, sz + 0.12), 0.026, 0.026, "brass_casings", segs=14)
        mb.box((sx + 0.36, sy - 0.04, sz + 0.08), (0.12, 0.22, 0.15), "gunmetal_parkerized", bevel=0.005)
        mb.box((sx, sy - 0.28, sz - 0.04), (0.44, 0.56, 0.055), "canvas_olive", bevel=0.010)
    elif kind_key == "Lotfe7":
        mb.cyl((sx, sy + 0.02, sz - 0.06), (sx, sy + 0.02, sz + 0.13), 0.058, 0.052, "gunmetal_blued", segs=20)
        for ox in (-0.072, 0.072):
            mb.cyl((sx + ox, sy + 0.02, sz + 0.06), (sx + ox * 1.38, sy + 0.02, sz + 0.06), 0.026, 0.026, "brass_casings", segs=14)
        mb.cyl((sx, sy - 0.02, sz + 0.13), (sx, sy - 0.05, sz + 0.16), 0.026, 0.022, "rubber_grip", segs=14)
        mb.box((sx + 0.32, sy - 0.08, sz + 0.08), (0.13, 0.16, 0.14), "rlm66_dark_grey", bevel=0.004)
    else:  # GoerzGv219
        for ox in (-0.15, 0.15):
            mb.cyl((sx + ox, sy, sz - 0.08), (sx + ox, sy, sz + 0.08), 0.012, 0.012, "gunmetal_parkerized", segs=10)
        mb.cyl((sx - 0.16, sy, sz + 0.04), (sx + 0.16, sy, sz + 0.04), 0.015, 0.015, "brass_casings", segs=12)
        mb.ring((sx, sy + 0.10, sz - 0.10), (0.0, 0.0, 1.0), 0.24, 0.018, "corrugated_alu", segs=24, tube_segs=8)
    flat_c = Vector(eye_offset) + ld * 0.62
    mb.ring(tuple(flat_c), tuple(ld), 0.22, 0.016, "gunmetal_parkerized", segs=24, tube_segs=8)
    sight_obj = mb.finish(f"Bombsight_{station_id}_{kind_key}", parent_root, collection)
    look_rot = _dir_to_euler_bl(ld)
    eye_track = create_empty(f"EyeTrack_{station_id}", eye_offset, parent_root, collection, rotation_euler=look_rot, display_size=0.09)
    eye_ads = create_empty(f"EyeAds_{station_id}", tuple(Vector(eye_offset) + ld * 0.22), parent_root, collection, rotation_euler=look_rot, display_size=0.07)
    return {"bay": bay, "sight": sight_obj, "eye_track": eye_track, "eye_ads": eye_ads}


def build_radar_operator_station(station_id: str, parent_root: bpy.types.Object, collection: bpy.types.Collection,
                                 *, paint: str = "rlm66_dark_grey", eye_offset: Vec3 = (0.0, -0.34, 0.18)) -> dict[str, bpy.types.Object]:
    """Bf 110 G-4 FuG 220b SN-2 radar operator console w/ dual green phosphor CRTs."""
    mb = MeshBuilder()
    mb.box((0.0, 0.18, -0.14), (0.46, 0.26, 0.24), paint, bevel=0.006)
    for ox in (-0.11, 0.11):
        mb.cyl((ox, 0.045, -0.10), (ox, 0.06, -0.10), 0.062, 0.058, "rubber_grip", segs=20)
        mb.cyl((ox, 0.048, -0.10), (ox, 0.054, -0.10), 0.052, 0.052, "crt_phosphor_green", segs=20)
    mb.cyl((0.0, 0.045, -0.05), (0.0, 0.055, -0.05), 0.011, 0.011, "warning_lamp_red", segs=10)
    for kx in (-0.18, -0.05, 0.05, 0.18):
        mb.cyl((kx, 0.032, -0.21), (kx, 0.052, -0.21), 0.012, 0.010, "steel_machined", segs=12)
    return {"console": mb.finish(f"RadarConsole_{station_id}_FuG220b", parent_root, collection),
            "eye_track": create_empty(f"EyeTrack_{station_id}", eye_offset, parent_root, collection, display_size=0.09)}


# ---------------------------------------------------------------------------
# Export & Self-Test Verification CLI
# ---------------------------------------------------------------------------


def export_stations_glb(filepath: str | Path, objects: Sequence[bpy.types.Object]) -> None:
    """Export station hierarchy (including Empties & PBR materials) to glTF 2.0 GLB."""
    Path(filepath).parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    if objects:
        bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.export_scene.gltf(filepath=str(filepath), export_format="GLB", use_selection=True, export_apply=True,
                              export_yup=True, export_materials="EXPORT", export_texcoords=True, export_normals=True,
                              export_tangents=False, export_animations=False, export_cameras=False, export_lights=False, export_extras=True)


def _raycast_station_clear(root_obj: bpy.types.Object, eye_obj: bpy.types.Object) -> tuple[bool, str]:
    depsgraph, eye_w = bpy.context.evaluated_depsgraph_get(), eye_obj.matrix_world.translation
    rdir = (eye_obj.matrix_world.to_3x3() @ Vector((0.0, 1.0, 0.0))).normalized()
    q, meshes = [root_obj], []
    while q:
        cur = q.pop()
        meshes.append(cur) if cur.type == "MESH" else None
        q.extend(cur.children)
    for obj in meshes:
        mats, bm = list(obj.data.materials), bmesh.new()
        bm.from_object(obj, depsgraph)
        bm.transform(obj.matrix_world)
        verts = [v.co.copy() for v in bm.verts]
        polys = [(vs[0], vs[i], vs[i + 1]) for f in bm.faces
                 if not (f.material_index < len(mats) and mats[f.material_index] and mats[f.material_index].name in ("perspex_clear", "sight_combiner_glass"))
                 for vs in ([v.index for v in f.verts],) for i in range(1, len(vs) - 1)]
        bm.free()
        if polys and (res := BVHTree.FromPolygons(verts, polys).ray_cast(eye_w + rdir * 0.05, rdir, 1.95))[0] is not None:
            return False, f"blocked by {obj.name} at {res[3] + 0.05:.3f} m"
    return True, "clear"


def run_self_test(out_dir: Path) -> int:
    """Build showcase GLB exercising ALL weapons, sights, turrets, bays, bombsights & materials."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    col = bpy.data.collections.new("KitShowcase")
    bpy.context.scene.collection.children.link(col)
    specs = [
        ("m2_single_waist",  build_weapon_m2_50_single,     build_sight_spider,          lambda s, h: build_waist_window_bay(s, h["root"], col, side=-1), -90.0, False, False),
        ("m2_twin_top",      build_weapon_m2_50_twin,       build_sight_computing_gyro,  lambda s, h: build_turret_sperry_top(s, h["yaw"], col), 0.0, False, True),
        ("m2_twin_ball",     build_weapon_m2_50_twin,       build_sight_computing_gyro,  lambda s, h: build_turret_sperry_ball(s, h["yaw"], h["pitch"], col)["sphere"], 0.0, False, True),
        ("m2_twin_chin",     build_weapon_m2_50_twin,       build_sight_reflector_fixed, lambda s, h: build_turret_bendix_chin(s, h["yaw"], col), 0.0, False, True),
        ("m2_twin_martin",   build_weapon_m2_50_twin,       build_sight_reflector_fixed, lambda s, h: build_turret_martin_250ce(s, h["yaw"], col), 0.0, False, True),
        ("m2_twin_cheyenne", build_weapon_m2_50_twin,       build_sight_reflector_fixed, lambda s, h: build_turret_cheyenne_tail(s, h["yaw"], col), 180.0, False, True),
        ("b303_twin_fn",     build_weapon_browning303_twin, build_sight_reflector_fixed, lambda s, h: build_turret_fn_twin(s, h["yaw"], col), 0.0, False, True),
        ("b303_quad_fn20",   build_weapon_browning303_quad, build_sight_reflector_fixed, lambda s, h: build_turret_fn20_quad(s, h["yaw"], col, night_ops_cutout=True), 180.0, False, True),
        ("b303_quad_bp",     build_weapon_browning303_quad, build_sight_reflector_fixed, lambda s, h: build_turret_bp_quad(s, h["yaw"], col), 180.0, False, True),
        ("vickers_k_nose",   build_weapon_vickers_k,        build_sight_weathervane,     lambda s, h: build_glazed_nose_bay(s, h["root"], col, paint="raf_grey_green"), 0.0, True, False),
        ("mg15_dorsal",      build_weapon_mg15,             build_sight_ring_and_bead,   lambda s, h: build_open_dorsal_ring(s, h["root"], col, corrugated=True), 180.0, True, False),
        ("mg81_waist",       build_weapon_mg81_single,      build_sight_iron_post,       lambda s, h: build_waist_window_bay(s, h["root"], col, side=1, glazed=True), 90.0, False, False),
        ("mg81z_bola",       build_weapon_mg81z_twin,       build_sight_ring_and_bead,   lambda s, h: build_ventral_gondola_bay(s, h["root"], col), 180.0, False, False),
        ("mg131_dl131",      build_weapon_mg131,            build_sight_reflector_fixed, lambda s, h: build_turret_dl131_hood(s, h["yaw"], col), 180.0, False, True),
        ("mgff_nose",        build_weapon_mgff,             build_sight_iron_post,       lambda s, h: build_glazed_nose_bay(s, h["root"], col, paint="raf_grey_green", geodetic=True), 0.0, True, False),
    ]
    enc_checks, stations_meta, errors = [], [], []
    for i, (sid, w_fn, s_fn, e_fn, az0, is_drum, has_comb) in enumerate(specs):
        h = create_station_hierarchy(sid, ((i % 5) * 4.5, (i // 5) * 4.5, 0.0), col, start_az_deg=az0)
        w = w_fn(sid, h["pitch"], col)
        s = s_fn(sid, h["pitch"], col, sight_origin=w["recommended_sight_origin"])
        eye_tr = create_empty(f"EyeTrack_{sid}", w["recommended_eye_track"], h["pitch"], col, display_size=0.09)
        enc_checks.append((e_fn(sid, h), w["recommended_eye_track"]))
        stations_meta.append({"id": sid, "root": h["root"], "eye_track": eye_tr, "eye_ads": s["eye_ads"],
                              "is_drum": is_drum, "has_combiner": has_comb, "barrels": len(w["recoil_nodes"])})
    for j, bkind in enumerate(("NordenM9", "RafMk14", "RafSabs", "Lotfe7", "GoerzGv219")):
        sid = f"bomb_{bkind.lower()}"
        root = create_empty(f"Station_{sid}_Root", (j * 4.5, 14.0, 0.0), None, col, display_size=0.14)
        bs = build_bombardier_station(sid, root, col, sight_kind=bkind)
        stations_meta.append({"id": sid, "root": root, "eye_track": bs["eye_track"], "eye_ads": bs["eye_ads"], "is_bomb": True})
    r_root = create_empty("Station_radar_op_Root", (22.5, 14.0, 0.0), None, col, display_size=0.14)
    stations_meta.append({"id": "radar_op", "root": r_root, "eye_track": build_radar_operator_station("radar_op", r_root, col)["eye_track"], "eye_ads": None, "is_obs": True})
    bpy.context.view_layer.update()

    total_tris, deg_faces, used_mats = 0, 0, set()
    for obj in col.objects:
        if obj.type != "MESH":
            continue
        used_mats.update(m.name.removesuffix("_ds") for m in obj.data.materials if m is not None)
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        total_tris += sum(max(0, len(f.verts) - 2) for f in bm.faces)
        deg_faces += sum(1 for f in bm.faces if f.calc_area() < 1e-10)
        if any(not math.isfinite(c) for v in bm.verts for c in v.co):
            errors.append(f"{obj.name}: non-finite vertex")
        bm.free()
    if (missing := sorted(set(MATERIAL_PALETTE) - used_mats)):
        errors.append(f"unused palette materials: {missing}")
    if deg_faces:
        errors.append(f"found {deg_faces} degenerate zero-area faces")
    for enc_obj, eye_pt in enc_checks:
        if (ratio := ensure_inward_normals(enc_obj, eye_pt)) < 0.85:
            errors.append(f"{enc_obj.name}: inward normal ratio {ratio:.2f} < 0.85")
        errors.extend(f"{enc_obj.name}: material {m.name} has backface culling enabled" for m in enc_obj.data.materials if m and m.use_backface_culling)
    obj_names = {o.name for o in col.objects}
    for st in stations_meta:
        sid = st["id"]
        if not st.get("is_bomb") and not st.get("is_obs"):
            req = [f"Station_{sid}_Root", f"TurretYaw_{sid}", f"TurretPitch_{sid}", f"EyeTrack_{sid}", f"EyeAds_{sid}"]
            req += [n for k in range(st["barrels"]) for n in (f"BarrelRecoil_{sid}_{k}", f"MuzzleRef_{sid}_{k}")]
            req += [f"MagazineDrum_{sid}", f"ChargingHandle_{sid}"] if st["is_drum"] else []
            req += [f"SightCombiner_{sid}"] if st["has_combiner"] else []
            errors.extend(f"missing contract node {r}" for r in req if r not in obj_names)
        for ek in ("eye_track", "eye_ads"):
            if (eo := st.get(ek)) is not None and not (res := _raycast_station_clear(st["root"], eo))[0]:
                errors.append(f"{sid} {eo.name} sightline obstructed: {res[1]}")

    out_dir.mkdir(parents=True, exist_ok=True)
    glb_path = out_dir / "kit_showcase.glb"
    export_stations_glb(glb_path, list(col.objects))
    size_kb = glb_path.stat().st_size / 1024.0
    report = {"status": "PASS" if not errors else "FAIL", "stations": len(stations_meta), "objects": len(col.objects),
              "total_tris": total_tris, "materials_used": len(used_mats), "materials_palette": len(MATERIAL_PALETTE),
              "glb_path": str(glb_path), "glb_size_kb": round(size_kb, 1), "errors": errors}
    (out_dir / "selftest_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"GUNNER_KIT SELF-TEST {report['status']}: {report['stations']} stations, {total_tris} tris, "
          f"{len(used_mats)}/{len(MATERIAL_PALETTE)} PBR materials, GLB={size_kb:.1f} KB")
    for e in errors:
        print(f"  ERROR: {e}", file=sys.stderr)
    return 0 if not errors else 1


def _main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Iron Skies Gunner/Bombardier 3D Kit")
    parser.add_argument("--self-test", type=Path, help="Output directory for showcase GLB self-test")
    args = parser.parse_args(argv)
    return run_self_test(args.self_test.expanduser().resolve()) if args.self_test is not None else 0


if __name__ == "__main__":
    raise SystemExit(_main())
