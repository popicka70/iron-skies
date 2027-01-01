"""Shared procedural WW1/WW2 exterior pilot & crew kit for Iron Skies.

100% original procedural Blender geometry (Protected, ADR-0015, LICENSE-ASSETS.md).
Zero swastikas or forbidden insignia anywhere in geometry or materials.

Conventions (matching aircraft_common.py):
  * Metres, scale 1.0.
  * +X right, +Y forward, +Z up.
  * Origin of each built crew member is anchored at the crew member's eye line
    (`eye_m + head_offset` in world space), rotated around Z by `yaw_deg` (0 = fwd,
    180 = aft-facing rear gunner).
  * Vertex ambient occlusion is raycast-baked into corner color attribute `AO` and
    multiplied into Base Color inside Principled BSDF (matching build_spitfire_pilot.py).

Supports 7 era/nation uniform presets:
  ww1_german, ww1_entente_uk, ww1_entente_fr,
  ww2_luftwaffe, ww2_vvs, ww2_raf, ww2_ijn
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree


@dataclass(frozen=True)
class CrewSpec:
    role: str
    eye_m: tuple[float, float, float]
    preset: str
    scale: float = 1.0
    head_offset: tuple[float, float, float] = (0.0, 0.0, 0.0)
    yaw_deg: float = 0.0
    lean_deg: float = 10.0
    head_yaw_deg: float = 8.0
    head_pitch_deg: float = -2.0
    head_roll_deg: float = 1.0
    shoulder_scale: float = 1.0
    arm_spread: float = 1.0
    pose: str = "pilot"  # "pilot" | "gunner" | "observer"
    scarf_trail: bool = False
    scarf_dir: float = -1.0  # -1 = trails port, +1 = trails stbd
    fur_collar: bool | None = None
    oxygen_mask: bool | None = None
    include_legs: bool = True
    leg_scale: float = 1.0
    open_cockpit: bool = False


# ---------------------------------------------------------------------------
# Era / Nation Uniform Presets (zero swastikas)
# ---------------------------------------------------------------------------

PRESETS: dict[str, dict[str, Any]] = {
    "ww1_german": {
        "suit": ((0.14, 0.09, 0.06), 0.48, 0.0, 0.48),         # deep dark brown leather coat
        "trousers": ((0.13, 0.09, 0.06), 0.56, 0.0, 0.40),
        "vest": ((0.14, 0.09, 0.06), 0.50, 0.0, 0.46),
        "vest_trim": ((0.11, 0.07, 0.05), 0.58, 0.0, 0.38),
        "scarf": ((0.94, 0.92, 0.87), 0.70, 0.0, 0.34),        # crisp flowing white silk
        "fur": ((0.82, 0.73, 0.56), 0.94, 0.0, 0.18),          # creamy shearling collar
        "harness": ((0.30, 0.21, 0.14), 0.74, 0.0, 0.30),      # dark leather belt/straps
        "buckle": ((0.76, 0.62, 0.30), 0.30, 0.88, 0.58),      # brass
        "helmet": ((0.17, 0.10, 0.06), 0.46, 0.0, 0.52),       # rich dark brown leather
        "helmet_trim": ((0.64, 0.52, 0.36), 0.86, 0.0, 0.24),
        "earcup": ((0.16, 0.10, 0.07), 0.56, 0.0, 0.40),
        "goggle_frame": ((0.72, 0.58, 0.28), 0.30, 0.86, 0.58), # brass rims
        "goggle_bezel": ((0.76, 0.63, 0.32), 0.26, 0.90, 0.60),
        "goggle_style": "round_brass",
        "helmet_style": "ww1_leather",
        "life_vest": "none",
        "fur_collar": True,
        "oxygen_mask": False,
        "strap": ((0.26, 0.18, 0.12), 0.66, 0.0, 0.34),
        "glove": ((0.17, 0.11, 0.07), 0.54, 0.0, 0.44),
        "boot": ((0.14, 0.10, 0.07), 0.68, 0.0, 0.34),
    },
    "ww1_entente_uk": {
        "suit": ((0.44, 0.36, 0.23), 0.76, 0.0, 0.30),         # tan-olive Sidcot coat
        "trousers": ((0.38, 0.31, 0.20), 0.80, 0.0, 0.26),
        "vest": ((0.41, 0.33, 0.21), 0.78, 0.0, 0.28),
        "vest_trim": ((0.30, 0.23, 0.15), 0.82, 0.0, 0.25),
        "scarf": ((0.84, 0.79, 0.67), 0.74, 0.0, 0.30),        # cream silk scarf
        "fur": ((0.32, 0.21, 0.14), 0.94, 0.0, 0.16),          # dark brown fur collar
        "harness": ((0.46, 0.37, 0.25), 0.82, 0.0, 0.25),
        "buckle": ((0.74, 0.60, 0.30), 0.32, 0.88, 0.55),
        "helmet": ((0.29, 0.19, 0.12), 0.52, 0.0, 0.46),
        "helmet_trim": ((0.64, 0.55, 0.40), 0.86, 0.0, 0.22),
        "earcup": ((0.22, 0.15, 0.10), 0.58, 0.0, 0.38),
        "goggle_frame": ((0.68, 0.58, 0.36), 0.32, 0.78, 0.55), # Triplex brass/metal
        "goggle_bezel": ((0.78, 0.80, 0.82), 0.22, 0.92, 0.62),
        "goggle_style": "round_brass",
        "helmet_style": "ww1_leather",
        "life_vest": "none",
        "fur_collar": True,
        "oxygen_mask": False,
        "strap": ((0.34, 0.25, 0.17), 0.72, 0.0, 0.30),
        "glove": ((0.24, 0.16, 0.10), 0.56, 0.0, 0.42),
        "boot": ((0.18, 0.12, 0.08), 0.72, 0.0, 0.32),
    },
    "ww1_entente_fr": {
        "suit": ((0.20, 0.13, 0.10), 0.55, 0.0, 0.44),         # dark cordovan leather coat
        "trousers": ((0.25, 0.32, 0.42), 0.86, 0.0, 0.24),     # horizon blue trousers
        "vest": ((0.26, 0.34, 0.45), 0.84, 0.0, 0.26),         # horizon blue trim/muffler
        "vest_trim": ((0.18, 0.11, 0.08), 0.62, 0.0, 0.38),
        "scarf": ((0.85, 0.82, 0.74), 0.74, 0.0, 0.30),        # cream silk
        "fur": ((0.36, 0.30, 0.25), 0.94, 0.0, 0.18),          # warm taupe fur collar
        "harness": ((0.34, 0.24, 0.16), 0.76, 0.0, 0.28),
        "buckle": ((0.74, 0.60, 0.30), 0.32, 0.88, 0.55),
        "helmet": ((0.24, 0.15, 0.10), 0.50, 0.0, 0.46),
        "helmet_trim": ((0.36, 0.45, 0.56), 0.84, 0.0, 0.24),  # horizon-blue piping
        "earcup": ((0.18, 0.12, 0.08), 0.58, 0.0, 0.38),
        "goggle_frame": ((0.70, 0.56, 0.30), 0.30, 0.84, 0.56),
        "goggle_bezel": ((0.78, 0.80, 0.82), 0.24, 0.90, 0.60),
        "goggle_style": "round_brass",
        "helmet_style": "ww1_leather",
        "life_vest": "none",
        "fur_collar": True,
        "oxygen_mask": False,
        "strap": ((0.28, 0.19, 0.13), 0.70, 0.0, 0.32),
        "glove": ((0.21, 0.13, 0.09), 0.56, 0.0, 0.42),
        "boot": ((0.15, 0.10, 0.07), 0.70, 0.0, 0.32),
    },
    "ww2_luftwaffe": {
        "suit": ((0.23, 0.26, 0.31), 0.88, 0.0, 0.24),         # Fliegerbluse blue-grey
        "trousers": ((0.20, 0.23, 0.27), 0.90, 0.0, 0.22),
        "vest": ((0.82, 0.69, 0.24), 0.82, 0.0, 0.26),         # yellow Schwimmweste
        "vest_trim": ((0.64, 0.52, 0.18), 0.86, 0.0, 0.24),
        "scarf": ((0.78, 0.76, 0.70), 0.76, 0.0, 0.28),
        "fur": ((0.52, 0.44, 0.34), 0.92, 0.0, 0.20),
        "harness": ((0.30, 0.23, 0.16), 0.82, 0.0, 0.26),      # dark brown leather harness
        "buckle": ((0.62, 0.64, 0.66), 0.28, 0.88, 0.56),      # grey steel quick-release
        "helmet": ((0.25, 0.18, 0.13), 0.54, 0.0, 0.44),       # LKpW 101 brown leather
        "helmet_trim": ((0.50, 0.40, 0.29), 0.82, 0.0, 0.26),
        "earcup": ((0.21, 0.15, 0.11), 0.58, 0.0, 0.40),
        "goggle_frame": ((0.22, 0.23, 0.25), 0.34, 0.55, 0.48), # Auer dark-grey frame
        "goggle_bezel": ((0.56, 0.58, 0.60), 0.26, 0.82, 0.58),
        "goggle_style": "auer",
        "helmet_style": "lkpw101",
        "life_vest": "schwimmweste",
        "fur_collar": False,
        "oxygen_mask": True,
        "strap": ((0.29, 0.22, 0.16), 0.80, 0.0, 0.26),
        "glove": ((0.22, 0.17, 0.13), 0.60, 0.0, 0.38),
        "boot": ((0.16, 0.13, 0.10), 0.74, 0.0, 0.30),
    },
    "ww2_vvs": {
        "suit": ((0.34, 0.32, 0.21), 0.88, 0.0, 0.24),         # khaki-olive kombez
        "trousers": ((0.30, 0.28, 0.19), 0.90, 0.0, 0.22),
        "vest": ((0.29, 0.25, 0.17), 0.88, 0.0, 0.24),
        "vest_trim": ((0.22, 0.18, 0.12), 0.88, 0.0, 0.22),
        "scarf": ((0.83, 0.78, 0.66), 0.76, 0.0, 0.28),
        "fur": ((0.36, 0.27, 0.19), 0.94, 0.0, 0.16),          # dark brown fur collar
        "harness": ((0.44, 0.34, 0.22), 0.82, 0.0, 0.26),      # tan-brown leather/webbing
        "buckle": ((0.64, 0.65, 0.66), 0.30, 0.88, 0.56),
        "helmet": ((0.24, 0.16, 0.11), 0.52, 0.0, 0.45),       # ShL dark leather helmet
        "helmet_trim": ((0.54, 0.43, 0.30), 0.86, 0.0, 0.22),
        "earcup": ((0.19, 0.13, 0.09), 0.58, 0.0, 0.38),
        "goggle_frame": ((0.20, 0.20, 0.19), 0.36, 0.45, 0.46),
        "goggle_bezel": ((0.62, 0.62, 0.58), 0.28, 0.82, 0.56),
        "goggle_style": "vvs_round",
        "helmet_style": "shl",
        "life_vest": "none",
        "fur_collar": False,
        "oxygen_mask": False,
        "strap": ((0.33, 0.24, 0.17), 0.78, 0.0, 0.28),
        "glove": ((0.22, 0.15, 0.10), 0.60, 0.0, 0.38),
        "boot": ((0.16, 0.12, 0.09), 0.76, 0.0, 0.30),
    },
    "ww2_raf": {
        "suit": ((0.21, 0.25, 0.30), 0.90, 0.0, 0.25),         # RAF blue-grey serge
        "trousers": ((0.20, 0.24, 0.29), 0.90, 0.0, 0.24),
        "vest": ((0.72, 0.64, 0.42), 0.86, 0.0, 0.28),         # 1941 Mae West
        "vest_trim": ((0.58, 0.50, 0.32), 0.88, 0.0, 0.25),
        "scarf": ((0.80, 0.76, 0.66), 0.74, 0.0, 0.32),
        "fur": ((0.68, 0.60, 0.45), 0.92, 0.0, 0.20),
        "harness": ((0.61, 0.54, 0.40), 0.88, 0.0, 0.24),      # Sutton harness
        "buckle": ((0.72, 0.60, 0.34), 0.34, 0.86, 0.55),      # brass
        "helmet": ((0.31, 0.23, 0.17), 0.54, 0.0, 0.45),       # Type C
        "helmet_trim": ((0.70, 0.62, 0.46), 0.84, 0.0, 0.25),  # chamois
        "earcup": ((0.12, 0.125, 0.13), 0.60, 0.0, 0.44),      # black rubber cups
        "goggle_frame": ((0.22, 0.33, 0.41), 0.36, 0.40, 0.48), # Mk VIII blue-grey
        "goggle_bezel": ((0.78, 0.80, 0.82), 0.20, 0.92, 0.62),
        "goggle_style": "mk8",
        "helmet_style": "type_c",
        "life_vest": "mae_west",
        "fur_collar": False,
        "oxygen_mask": True,
        "strap": ((0.62, 0.55, 0.41), 0.88, 0.0, 0.22),
        "glove": ((0.27, 0.18, 0.13), 0.58, 0.0, 0.42),
        "boot": ((0.18, 0.14, 0.11), 0.78, 0.0, 0.30),
    },
    "ww2_ijn": {
        "suit": ((0.40, 0.32, 0.21), 0.84, 0.0, 0.26),         # khaki-brown Type 98 flight suit
        "trousers": ((0.35, 0.28, 0.18), 0.86, 0.0, 0.24),
        "vest": ((0.48, 0.43, 0.29), 0.84, 0.0, 0.26),         # tan-olive kapok vest
        "vest_trim": ((0.34, 0.30, 0.20), 0.86, 0.0, 0.24),
        "scarf": ((0.95, 0.93, 0.88), 0.68, 0.0, 0.36),        # crisp white silk scarf
        "fur": ((0.78, 0.68, 0.52), 0.94, 0.0, 0.18),          # cream-tan rabbit fur
        "harness": ((0.27, 0.20, 0.14), 0.82, 0.0, 0.26),      # dark brown leather/canvas
        "buckle": ((0.72, 0.59, 0.32), 0.32, 0.86, 0.56),      # brass
        "helmet": ((0.27, 0.17, 0.11), 0.50, 0.0, 0.46),       # Type 98 dark brown leather
        "helmet_trim": ((0.80, 0.70, 0.54), 0.92, 0.0, 0.18),  # fur-lined trim
        "earcup": ((0.22, 0.14, 0.09), 0.56, 0.0, 0.40),
        "goggle_frame": ((0.20, 0.16, 0.13), 0.32, 0.45, 0.48), # dark-framed eagle-eye
        "goggle_bezel": ((0.78, 0.79, 0.80), 0.20, 0.92, 0.62),
        "goggle_style": "eagle_eye",
        "helmet_style": "type_98",
        "life_vest": "kapok",
        "fur_collar": True,
        "oxygen_mask": False,
        "strap": ((0.29, 0.21, 0.15), 0.76, 0.0, 0.28),
        "glove": ((0.23, 0.15, 0.10), 0.56, 0.0, 0.42),
        "boot": ((0.17, 0.12, 0.09), 0.74, 0.0, 0.30),
    },
}


# ---------------------------------------------------------------------------
# Material & Mesh Helpers
# ---------------------------------------------------------------------------


def srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def make_pbr_mat(
    name: str,
    srgb: tuple[float, float, float],
    roughness: float = 0.7,
    metallic: float = 0.0,
    specular: float = 0.45,
    coat: float = 0.0,
    coat_roughness: float = 0.15,
    use_vcol_ao: bool = True,
) -> bpy.types.Material:
    existing = bpy.data.materials.get(name)
    if existing is not None:
        return existing
    lin = tuple(srgb_to_linear(v) for v in srgb)
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*srgb, 1.0)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*lin, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = specular
    if "Coat Weight" in bsdf.inputs and coat > 0.0:
        bsdf.inputs["Coat Weight"].default_value = coat
        bsdf.inputs["Coat Roughness"].default_value = coat_roughness
    if use_vcol_ao:
        vcol = nodes.new("ShaderNodeVertexColor")
        vcol.layer_name = "AO"
        mix = nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        mix.inputs["A"].default_value = (*lin, 1.0)
        links.new(vcol.outputs["Color"], mix.inputs["B"])
        links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    return mat


def create_preset_materials(preset_name: str) -> dict[str, bpy.types.Material]:
    p = PRESETS[preset_name]
    pfx = f"pilot_{preset_name}"
    mats: dict[str, bpy.types.Material] = {}
    for key in (
        "suit", "trousers", "vest", "vest_trim", "scarf", "fur",
        "harness", "buckle", "helmet", "helmet_trim", "earcup",
        "goggle_frame", "goggle_bezel", "strap", "glove", "boot",
    ):
        srgb, rough, met, spec = p[key]
        mats[key] = make_pbr_mat(f"{pfx}_{key}", srgb, roughness=rough, metallic=met, specular=spec)
    mats["skin"] = make_pbr_mat(f"{pfx}_skin", (0.72, 0.54, 0.44), roughness=0.58, specular=0.38)
    mats["rubber_black"] = make_pbr_mat(f"{pfx}_rubber_black", (0.12, 0.125, 0.13), roughness=0.60, specular=0.44)
    mats["mask_rubber"] = make_pbr_mat(f"{pfx}_mask_rubber", (0.27, 0.28, 0.28), roughness=0.74, specular=0.32)
    mats["goggle_lens"] = make_pbr_mat(
        f"{pfx}_goggle_lens", (0.10, 0.15, 0.18),
        roughness=0.05, metallic=0.22, specular=0.95, coat=1.0, coat_roughness=0.03,
    )
    return mats


def _seg(base: int, seg_scale: float, minimum: int = 6) -> int:
    return max(minimum, int(round(base * seg_scale)))


def add_loft(
    name: str,
    rings: list[list[Vector]],
    mat: bpy.types.Material,
    col: bpy.types.Collection,
    cap_start: bool = True,
    cap_end: bool = True,
    smooth: bool = True,
) -> bpy.types.Object:
    bm = bmesh.new()
    bm_rings = [[bm.verts.new(p) for p in ring] for ring in rings]
    n = len(rings[0])
    for r0, r1 in zip(bm_rings, bm_rings[1:]):
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
    if cap_start:
        c0 = bm.verts.new(sum(rings[0], Vector()) / n)
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((c0, bm_rings[0][j], bm_rings[0][i]))
    if cap_end:
        c1 = bm.verts.new(sum(rings[-1], Vector()) / n)
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((c1, bm_rings[-1][i], bm_rings[-1][j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat)
    if smooth:
        for poly in mesh.polygons:
            poly.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    return obj


def ellipse_ring(
    center: Vector,
    rx: float,
    ry: float,
    n: int = 16,
    tilt_x: float = 0.0,
    squash_back: float = 1.0,
    squash_front: float = 1.0,
    wave_amp: float = 0.0,
    wave_freq: int = 4,
) -> list[Vector]:
    rot = Matrix.Rotation(tilt_x, 3, "X")
    pts = []
    for i in range(n):
        a = i * math.tau / n
        ca, sa = math.cos(a), math.sin(a)
        x = rx * ca
        y = ry * sa * (squash_front if sa >= 0.0 else squash_back)
        if wave_amp > 0.0:
            w = 1.0 + wave_amp * math.cos(wave_freq * a)
            x *= w
            y *= w
        pts.append(center + (rot @ Vector((x, y, 0.0))))
    return pts


def add_tube(
    name: str,
    points: list[Vector],
    radii: list[float] | float,
    mat: bpy.types.Material,
    col: bpy.types.Collection,
    segs: int = 10,
    cap_start: bool = True,
    cap_end: bool = True,
    oval_x: float = 1.0,
    corrugate_amp: float = 0.0,
) -> bpy.types.Object:
    r_list = [float(radii)] * len(points) if isinstance(radii, (int, float)) else list(radii)
    tangents = []
    for i, p in enumerate(points):
        if i == 0:
            t = (points[1] - p).normalized()
        elif i == len(points) - 1:
            t = (p - points[-2]).normalized()
        else:
            t = (points[i + 1] - points[i - 1]).normalized()
        tangents.append(t)

    up = Vector((0.0, 0.0, 1.0)) if abs(tangents[0].z) < 0.9 else Vector((1.0, 0.0, 0.0))
    nrm = tangents[0].cross(up).normalized()
    binrm = tangents[0].cross(nrm).normalized()

    rings = []
    for i, (p, t, r) in enumerate(zip(points, tangents, r_list)):
        if i > 0:
            axis = tangents[i - 1].cross(t)
            if axis.length > 1e-6:
                ang = tangents[i - 1].angle(t)
                q = Matrix.Rotation(ang, 3, axis.normalized())
                nrm = (q @ nrm).normalized()
                binrm = t.cross(nrm).normalized()
        rad = r * (1.0 + corrugate_amp * (1.0 if i % 2 == 0 else -1.0)) if corrugate_amp > 0.0 else r
        ring = []
        for k in range(segs):
            a = k * math.tau / segs
            offset = nrm * (math.cos(a) * rad * oval_x) + binrm * (math.sin(a) * rad)
            ring.append(p + offset)
        rings.append(ring)
    return add_loft(name, rings, mat, col, cap_start=cap_start, cap_end=cap_end, smooth=True)


def add_strap_ribbon(
    name: str,
    points: list[Vector],
    normals: list[Vector],
    width: float,
    thickness: float,
    mat: bpy.types.Material,
    col: bpy.types.Collection,
) -> bpy.types.Object:
    rings = []
    hw = width * 0.5
    ht = thickness * 0.5
    for i, (p, n) in enumerate(zip(points, normals)):
        if i == 0:
            t = (points[1] - p).normalized()
        elif i == len(points) - 1:
            t = (p - points[-2]).normalized()
        else:
            t = (points[i + 1] - points[i - 1]).normalized()
        n_orth = n - t * n.dot(t)
        if n_orth.length < 1e-5:
            n_orth = Vector((0.0, 0.0, 1.0))
        n_orth.normalize()
        side = t.cross(n_orth).normalized()
        rings.append([
            p - side * hw + n_orth * ht,
            p + side * hw + n_orth * ht,
            p + side * hw - n_orth * ht,
            p - side * hw - n_orth * ht,
        ])
    return add_loft(name, rings, mat, col, cap_start=True, cap_end=True, smooth=False)


def add_ellipsoid(
    name: str,
    center: Vector,
    radii: tuple[float, float, float],
    mat: bpy.types.Material,
    col: bpy.types.Collection,
    u_segs: int = 12,
    v_segs: int = 8,
    xform_fn=None,
) -> bpy.types.Object:
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=u_segs, v_segments=v_segs, radius=1.0)
    rx, ry, rz = radii
    for v in bm.verts:
        p = Vector((v.co.x * rx, v.co.y * ry, v.co.z * rz)) + center
        if xform_fn is not None:
            p = xform_fn(p)
        v.co = p
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat)
    for poly in mesh.polygons:
        poly.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    return obj


def add_cylinder_part(
    name: str,
    p0: Vector,
    p1: Vector,
    r0: float,
    r1: float,
    mat: bpy.types.Material,
    col: bpy.types.Collection,
    segs: int = 12,
    xform_fn=None,
    smooth: bool = True,
) -> bpy.types.Object:
    axis = p1 - p0
    length = axis.length
    mid = (p0 + p1) * 0.5
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r0, radius2=r1, depth=length
    )
    q = Vector((0.0, 0.0, 1.0)).rotation_difference(axis.normalized()).to_matrix().to_4x4()
    for v in bm.verts:
        p = mid + (q @ v.co)
        if xform_fn is not None:
            p = xform_fn(p)
        v.co = p
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat)
    if smooth:
        for poly in mesh.polygons:
            poly.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    return obj


# ---------------------------------------------------------------------------
# Crew Builder (local frame: origin = eye midpoint, +X right, +Y fwd, +Z up)
# ---------------------------------------------------------------------------


def _build_goggle_eye(
    prefix: str,
    side_sign: float,
    style: str,
    mats: dict[str, bpy.types.Material],
    col: bpy.types.Collection,
    head_to_local,
    seg_scale: float,
) -> list[bpy.types.Object]:
    if style == "round_brass":
        n = _seg(12, seg_scale, 8)
        contour_2d = [(math.cos(i * math.tau / n) * 0.025, math.sin(i * math.tau / n) * 0.024) for i in range(n)]
        yaw_deg, pitch_deg = 16.0, -4.0
        g_ctr = Vector((side_sign * 0.033, +0.091, +0.106))
        cushion_mul, frame_mul, bezel_mul, lens_mul = 1.15, 1.10, 0.99, 0.89
    elif style == "eagle_eye":
        contour_2d = [
            (-0.020, +0.011), (-0.002, +0.021), (+0.019, +0.020), (+0.031, +0.010),
            (+0.032, -0.004), (+0.021, -0.017), (+0.002, -0.018), (-0.015, -0.012), (-0.023, -0.001),
        ]
        if side_sign < 0:
            contour_2d = [(-x, z) for (x, z) in reversed(contour_2d)]
        yaw_deg, pitch_deg = 22.0, -6.0
        g_ctr = Vector((side_sign * 0.034, +0.092, +0.106))
        cushion_mul, frame_mul, bezel_mul, lens_mul = 1.12, 1.09, 0.97, 0.88
    elif style == "auer":
        contour_2d = [
            (-0.021, +0.012), (-0.003, +0.019), (+0.017, +0.017), (+0.028, +0.008),
            (+0.028, -0.006), (+0.016, -0.016), (-0.002, -0.017), (-0.019, -0.009),
        ]
        if side_sign < 0:
            contour_2d = [(-x, z) for (x, z) in reversed(contour_2d)]
        yaw_deg, pitch_deg = 18.0, -5.0
        g_ctr = Vector((side_sign * 0.034, +0.092, +0.106))
        cushion_mul, frame_mul, bezel_mul, lens_mul = 1.12, 1.08, 0.96, 0.87
    elif style == "vvs_round":
        n = _seg(10, seg_scale, 8)
        contour_2d = [(math.cos(i * math.tau / n) * 0.023, math.sin(i * math.tau / n) * 0.020) for i in range(n)]
        yaw_deg, pitch_deg = 15.0, -4.0
        g_ctr = Vector((side_sign * 0.033, +0.092, +0.106))
        cushion_mul, frame_mul, bezel_mul, lens_mul = 1.12, 1.07, 0.96, 0.86
    else:  # mk8
        contour_2d = [
            (-0.022, +0.012), (-0.004, +0.019), (+0.015, +0.018), (+0.028, +0.010),
            (+0.030, -0.005), (+0.020, -0.018), (+0.002, -0.019), (-0.014, -0.013), (-0.024, -0.002),
        ]
        if side_sign < 0:
            contour_2d = [(-x, z) for (x, z) in reversed(contour_2d)]
        yaw_deg, pitch_deg = 20.0, -6.0
        g_ctr = Vector((side_sign * 0.034, +0.092, +0.106))
        cushion_mul, frame_mul, bezel_mul, lens_mul = 1.12, 1.08, 0.96, 0.87

    g_rot = Matrix.Rotation(-side_sign * math.radians(yaw_deg), 3, "Z") @ Matrix.Rotation(math.radians(pitch_deg), 3, "X")

    def to_local(x2: float, y_depth: float, z2: float) -> Vector:
        return head_to_local(g_ctr + (g_rot @ Vector((x2, y_depth, z2))))

    out = []
    cush_rings = [
        [to_local(x * cushion_mul, -0.014, z * cushion_mul) for (x, z) in contour_2d],
        [to_local(x * (cushion_mul + 0.03), -0.005, z * (cushion_mul + 0.03)) for (x, z) in contour_2d],
        [to_local(x * frame_mul, +0.002, z * frame_mul) for (x, z) in contour_2d],
    ]
    out.append(add_loft(f"{prefix}_Cushion", cush_rings, mats["helmet"], col, cap_start=True, cap_end=False))

    frame_rings = [
        [to_local(x * frame_mul, -0.001, z * frame_mul) for (x, z) in contour_2d],
        [to_local(x * (frame_mul - 0.02), +0.010, z * (frame_mul - 0.02)) for (x, z) in contour_2d],
        [to_local(x * bezel_mul, +0.012, z * bezel_mul) for (x, z) in contour_2d],
    ]
    out.append(add_loft(f"{prefix}_Frame", frame_rings, mats["goggle_frame"], col, cap_start=False, cap_end=False, smooth=False))

    bezel_rings = [
        [to_local(x * bezel_mul, +0.010, z * bezel_mul) for (x, z) in contour_2d],
        [to_local(x * (bezel_mul - 0.02), +0.014, z * (bezel_mul - 0.02)) for (x, z) in contour_2d],
        [to_local(x * lens_mul, +0.014, z * lens_mul) for (x, z) in contour_2d],
    ]
    out.append(add_loft(f"{prefix}_Bezel", bezel_rings, mats["goggle_bezel"], col, cap_start=False, cap_end=False, smooth=False))

    lens_rings = [
        [to_local(x * lens_mul, +0.012, z * lens_mul) for (x, z) in contour_2d],
        [to_local(x * (lens_mul * 0.48), +0.0155, z * (lens_mul * 0.48)) for (x, z) in contour_2d],
    ]
    out.append(add_loft(f"{prefix}_Lens", lens_rings, mats["goggle_lens"], col, cap_start=False, cap_end=True, smooth=True))
    return out


def build_crew_parts(
    spec: CrewSpec,
    col: bpy.types.Collection,
    seg_scale: float = 1.0,
    tag: str = "Pilot",
) -> list[bpy.types.Object]:
    """Build one seated/standing crew member and transform into aircraft world space."""
    preset = PRESETS[spec.preset]
    mats = create_preset_materials(spec.preset)
    fur_on = preset["fur_collar"] if spec.fur_collar is None else spec.fur_collar
    mask_on = preset["oxygen_mask"] if spec.oxygen_mask is None else spec.oxygen_mask
    life_vest = preset["life_vest"]

    # Local pilot frame shifted so eye midpoint sits at (0, 0, 0) in unscaled local coords:
    # In build_spitfire_pilot.py eye line sits at y~+0.006, z~+0.766, HEAD_PIVOT=(0,-0.088,0.652)
    # Using exact shift (-0.0, -0.006, -0.766):
    #   HEAD_PIVOT -> (0, -0.094, -0.114), crown top -> z = +0.100, eyes -> (0, 0, 0)
    shift = Vector((0.0, -0.006, -0.766))
    sh_s = spec.shoulder_scale
    arm_s = spec.arm_spread
    leg_s = spec.leg_scale
    lean_off = (spec.lean_deg - 10.0) * 0.004  # small top-torso fore/aft shift for lean

    def p(x: float, y: float, z: float) -> Vector:
        return Vector((x, y, z)) + shift

    head_pivot = Vector((0.0, -0.088 - lean_off, 0.652)) + shift
    head_rot = Euler(
        (math.radians(spec.head_pitch_deg), math.radians(spec.head_roll_deg), math.radians(spec.head_yaw_deg)),
        "XYZ",
    ).to_matrix().to_4x4()

    def head_to_local(pt: Vector) -> Vector:
        return head_pivot + (head_rot @ pt)

    parts: list[bpy.types.Object] = []

    # --- 1. Pelvis & Torso ---
    n_torso = _seg(16, seg_scale, 10)
    torso_spec = [
        (p(0.0, -0.025, 0.162), 0.140 * sh_s, 0.112, 0.04, 0.88, 1.04, 0.010),
        (p(0.0, -0.032, 0.220), 0.150 * sh_s, 0.118, 0.10, 0.85, 1.02, 0.014),
        (p(0.0, -0.052, 0.295), 0.146 * sh_s, 0.112, 0.14, 0.82, 1.00, 0.016),
        (p(0.0, -0.072 - lean_off * 0.4, 0.375), 0.164 * sh_s, 0.114, 0.16, 0.80, 1.03, 0.015),
        (p(0.0, -0.090 - lean_off * 0.7, 0.455), 0.184 * sh_s, 0.116, 0.17, 0.78, 1.02, 0.011),
        (p(0.0, -0.102 - lean_off, 0.525), 0.194 * sh_s, 0.100, 0.16, 0.78, 0.96, 0.007),
        (p(0.0, -0.098 - lean_off, 0.568), 0.128 * sh_s, 0.078, 0.12, 0.84, 0.92, 0.0),
        (p(0.0, -0.090 - lean_off, 0.598), 0.068, 0.064, 0.05, 0.95, 0.98, 0.0),
    ]
    rings = [
        ellipse_ring(c, rx, ry, n=n_torso, tilt_x=tx, squash_back=sb, squash_front=sf, wave_amp=wa)
        for (c, rx, ry, tx, sb, sf, wa) in torso_spec
    ]
    parts.append(add_loft(f"{tag}Torso", rings, mats["suit"], col))

    # --- 2. Scarf & Fur Collar ---
    n_scarf = _seg(14, seg_scale, 10)
    scarf_rings = [
        ellipse_ring(p(0.0, -0.062 - lean_off, 0.548), 0.084 * min(1.0, sh_s + 0.04), 0.078, n=n_scarf, tilt_x=0.22, squash_front=1.24, wave_amp=0.05, wave_freq=5),
        ellipse_ring(p(0.0, -0.072 - lean_off, 0.582), 0.080, 0.079, n=n_scarf, tilt_x=0.12, squash_front=1.18, wave_amp=0.06, wave_freq=6),
        ellipse_ring(p(0.0, -0.080 - lean_off, 0.614), 0.072, 0.074, n=n_scarf, tilt_x=0.06, squash_front=1.10, wave_amp=0.04, wave_freq=5),
        ellipse_ring(p(0.0, -0.084 - lean_off, 0.638), 0.059, 0.062, n=n_scarf, tilt_x=0.02, squash_front=1.04, wave_amp=0.03, wave_freq=5),
    ]
    parts.append(add_loft(f"{tag}Scarf", scarf_rings, mats["scarf"], col))

    if spec.scarf_trail:
        sd = spec.scarf_dir
        # Two overlapping fluttering silk ribbons streaming clearly above rear coaming in the slipstream
        t1_pts = [
            p(sd * 0.052, -0.095 - lean_off, 0.618),
            p(sd * 0.095, -0.185 - lean_off, 0.642),
            p(sd * 0.138, -0.295 - lean_off, 0.632),
            p(sd * 0.168, -0.415 - lean_off, 0.648),
            p(sd * 0.192, -0.530 - lean_off, 0.636),
        ]
        t1_nrm = [Vector((sd * 0.25, 0.0, 0.96)).normalized(), Vector((sd * 0.45, 0.0, 0.89)).normalized(),
                  Vector((sd * 0.20, 0.0, 0.98)).normalized(), Vector((sd * 0.55, 0.0, 0.83)).normalized(),
                  Vector((sd * 0.30, 0.0, 0.95)).normalized()]
        parts.append(add_strap_ribbon(f"{tag}ScarfTailA", t1_pts, t1_nrm, 0.072, 0.009, mats["scarf"], col))

        t2_pts = [
            p(sd * 0.038, -0.105 - lean_off, 0.606),
            p(sd * 0.072, -0.195 - lean_off, 0.620),
            p(sd * 0.098, -0.300 - lean_off, 0.608),
            p(sd * 0.122, -0.398 - lean_off, 0.622),
        ]
        t2_nrm = [Vector((sd * 0.35, 0.0, 0.94)).normalized(), Vector((sd * 0.15, 0.0, 0.99)).normalized(),
                  Vector((sd * 0.48, 0.0, 0.88)).normalized(), Vector((sd * 0.22, 0.0, 0.97)).normalized()]
        parts.append(add_strap_ribbon(f"{tag}ScarfTailB", t2_pts, t2_nrm, 0.056, 0.008, mats["scarf"], col))

    if fur_on:
        # Plush scalloped shearling / fur roll collar wrapping neck & swept back slightly to showcase silk scarf
        fur_pts = [
            p(-0.092 * sh_s, -0.004 - lean_off, 0.514),
            p(-0.110 * sh_s, -0.052 - lean_off, 0.562),
            p(-0.088 * sh_s, -0.126 - lean_off, 0.584),
            p(0.0,           -0.156 - lean_off, 0.592),
            p(+0.088 * sh_s, -0.126 - lean_off, 0.584),
            p(+0.110 * sh_s, -0.052 - lean_off, 0.562),
            p(+0.092 * sh_s, -0.004 - lean_off, 0.514),
        ]
        fur_r = [0.028, 0.040, 0.044, 0.046, 0.044, 0.040, 0.028]
        parts.append(add_tube(f"{tag}FurCollar", fur_pts, fur_r, mats["fur"], col, segs=_seg(10, seg_scale, 7), oval_x=1.08, corrugate_amp=0.06))

    # --- 3. Legs & Boots ---
    if spec.include_legs:
        n_leg = _seg(10, seg_scale, 6)
        for side, s in (("L", -1.0), ("R", 1.0)):
            leg_pts = [
                p(s * 0.080 * sh_s, -0.018, 0.215),
                p(s * 0.092 * sh_s, +0.075 * leg_s, 0.215),
                p(s * 0.104 * sh_s, +0.165 * leg_s, 0.220),
                p(s * 0.112 * sh_s, +0.250 * leg_s, 0.214),
                p(s * 0.114 * sh_s, +0.305 * leg_s, 0.152),
                p(s * 0.116 * sh_s, +0.352 * leg_s, 0.068),
                p(s * 0.118 * sh_s, +0.395 * leg_s, -0.012),
            ]
            leg_rad = [0.070, 0.066, 0.060, 0.054, 0.050, 0.045, 0.040]
            parts.append(add_tube(f"{tag}Leg_{side}", leg_pts, leg_rad, mats["trousers"], col, segs=n_leg, oval_x=1.04))
            boot_pts = [
                p(s * 0.118 * sh_s, +0.395 * leg_s, -0.012),
                p(s * 0.118 * sh_s, +0.418 * leg_s, -0.072),
                p(s * 0.118 * sh_s, +0.452 * leg_s, -0.068),
            ]
            parts.append(add_tube(f"{tag}Boot_{side}", boot_pts, [0.044, 0.046, 0.036], mats["boot"], col, segs=_seg(8, seg_scale, 6)))

    # --- 4. Arms & Gauntlet Gloves ---
    n_arm = _seg(12, seg_scale, 8)
    n_glove = _seg(8, seg_scale, 6)
    ex = sh_s * arm_s
    if spec.pose == "gunner":
        # Both hands raised forward holding twin MG / ShKAS rear gun grips
        l_arm = [
            p(-0.142 * sh_s, -0.096 - lean_off, 0.506),
            p(-0.174 * ex,   -0.068 - lean_off, 0.494),
            p(-0.188 * ex,   +0.006, 0.440),
            p(-0.176 * ex,   +0.095, 0.432),
            p(-0.132 * ex,   +0.195, 0.478),
            p(-0.088 * ex,   +0.278, 0.522),
        ]
        r_arm = [
            p(+0.142 * sh_s, -0.096 - lean_off, 0.506),
            p(+0.174 * ex,   -0.068 - lean_off, 0.494),
            p(+0.188 * ex,   +0.006, 0.440),
            p(+0.176 * ex,   +0.095, 0.432),
            p(+0.132 * ex,   +0.195, 0.478),
            p(+0.088 * ex,   +0.278, 0.522),
        ]
        l_glv = [p(-0.092 * ex, +0.268, 0.518), p(-0.078 * ex, +0.308, 0.532), p(-0.066 * ex, +0.336, 0.530)]
        r_glv = [p(+0.092 * ex, +0.268, 0.518), p(+0.078 * ex, +0.308, 0.532), p(+0.066 * ex, +0.336, 0.530)]
    elif spec.pose == "observer":
        l_arm = [
            p(-0.142 * sh_s, -0.096 - lean_off, 0.506),
            p(-0.176 * ex,   -0.082 - lean_off, 0.490),
            p(-0.196 * ex,   -0.025, 0.415),
            p(-0.192 * ex,   +0.055, 0.348),
            p(-0.168 * ex,   +0.155, 0.340),
            p(-0.125 * ex,   +0.240, 0.352),
        ]
        r_arm = [
            p(+0.142 * sh_s, -0.096 - lean_off, 0.506),
            p(+0.176 * ex,   -0.082 - lean_off, 0.490),
            p(+0.196 * ex,   -0.025, 0.415),
            p(+0.192 * ex,   +0.055, 0.348),
            p(+0.168 * ex,   +0.155, 0.340),
            p(+0.125 * ex,   +0.240, 0.352),
        ]
        l_glv = [p(-0.128 * ex, +0.232, 0.350), p(-0.112 * ex, +0.278, 0.356), p(-0.092 * ex, +0.305, 0.350)]
        r_glv = [p(+0.128 * ex, +0.232, 0.350), p(+0.112 * ex, +0.278, 0.356), p(+0.092 * ex, +0.305, 0.350)]
    else:  # pilot (left on throttle, right on stick)
        l_arm = [
            p(-0.142 * sh_s, -0.096 - lean_off, 0.506),
            p(-0.178 * ex,   -0.086 - lean_off, 0.494),
            p(-0.198 * ex,   -0.040, 0.425),
            p(-0.208 * ex,   +0.032, 0.352),
            p(-0.214 * ex,   +0.124, 0.366),
            p(-0.218 * ex,   +0.212, 0.388),
        ]
        r_arm = [
            p(+0.142 * sh_s, -0.096 - lean_off, 0.506),
            p(+0.176 * ex,   -0.084 - lean_off, 0.494),
            p(+0.194 * ex,   -0.034, 0.422),
            p(+0.188 * ex,   +0.042, 0.336),
            p(+0.132 * ex,   +0.138, 0.322),
            p(+0.074 * ex,   +0.222, 0.330),
        ]
        l_glv = [p(-0.218 * ex, +0.204, 0.384), p(-0.220 * ex, +0.252, 0.398), p(-0.214 * ex, +0.296, 0.404)]
        r_glv = [p(+0.080 * ex, +0.214, 0.328), p(+0.054 * ex, +0.258, 0.336), p(+0.018 * ex, +0.292, 0.336)]

    arm_r = [0.060 * sh_s, 0.058 * sh_s, 0.051 * sh_s, 0.045 * sh_s, 0.041 * sh_s, 0.035 * sh_s]
    parts.append(add_tube(f"{tag}Arm_L", l_arm, arm_r, mats["suit"], col, segs=n_arm))
    parts.append(add_tube(f"{tag}Arm_R", r_arm, arm_r, mats["suit"], col, segs=n_arm))
    parts.append(add_tube(f"{tag}Glove_L", l_glv, [0.039 * sh_s, 0.033 * sh_s, 0.024 * sh_s], mats["glove"], col, segs=n_glove, oval_x=0.88))
    parts.append(add_tube(f"{tag}Glove_R", r_glv, [0.039 * sh_s, 0.033 * sh_s, 0.024 * sh_s], mats["glove"], col, segs=n_glove, oval_x=0.88))

    # --- 5. Life Vest (Mae West / Schwimmweste / Kapok) ---
    if life_vest in ("mae_west", "schwimmweste", "kapok"):
        n_vest = _seg(10, seg_scale, 8)
        puff = 1.15 if life_vest == "schwimmweste" else (0.95 if life_vest == "kapok" else 1.0)
        for side, s in (("L", -1.0), ("R", 1.0)):
            stations = [
                (s * 0.084 * sh_s, +0.078, 0.270, 0.058 * sh_s, 0.022 * puff, -s * 14.0, 0.10),
                (s * 0.094 * sh_s, +0.068, 0.345, 0.066 * sh_s, 0.032 * puff, -s * 16.0, 0.14),
                (s * 0.100 * sh_s, +0.048 - lean_off * 0.5, 0.428, 0.068 * sh_s, 0.035 * puff, -s * 18.0, 0.18),
                (s * 0.102 * sh_s, +0.016 - lean_off * 0.8, 0.506, 0.062 * sh_s, 0.028 * puff, -s * 18.0, 0.28),
                (s * 0.096 * sh_s, -0.048 - lean_off, 0.562, 0.050 * sh_s, 0.024 * puff, -s * 10.0, 0.95),
                (s * 0.084 * sh_s, -0.118 - lean_off, 0.575, 0.044 * sh_s, 0.021 * puff,  s * 15.0, 1.45),
            ]
            v_rings = []
            for xc, yf, z, hw, th, ydeg, tx in stations:
                rot = Matrix.Rotation(math.radians(ydeg), 3, "Z") @ Matrix.Rotation(tx, 3, "X")
                ctr = p(xc, yf, z)
                ring = []
                for k in range(n_vest):
                    a = k * math.tau / n_vest
                    ca, sa = math.cos(a), math.sin(a)
                    lx = math.copysign(abs(ca) ** 0.72, ca) * hw
                    ly = math.copysign(abs(sa) ** 0.72, sa) * th
                    ring.append(ctr + (rot @ Vector((lx, ly, 0.0))))
                v_rings.append(ring)
            parts.append(add_loft(f"{tag}Vest_{side}", v_rings, mats["vest"], col))

        yoke_pts = [
            p(-0.092 * sh_s, -0.105 - lean_off, 0.574),
            p(-0.070 * sh_s, -0.146 - lean_off, 0.586),
            p(0.0,           -0.162 - lean_off, 0.592),
            p(+0.070 * sh_s, -0.146 - lean_off, 0.586),
            p(+0.092 * sh_s, -0.105 - lean_off, 0.574),
        ]
        parts.append(add_tube(f"{tag}VestCollar", yoke_pts, [0.030, 0.033, 0.036, 0.033, 0.030], mats["vest"], col, segs=_seg(10, seg_scale, 7), oval_x=0.68))

        belt_pts = [
            p(-0.136 * sh_s, +0.020, 0.275),
            p(-0.078 * sh_s, +0.090, 0.272),
            p(0.0,           +0.102, 0.270),
            p(+0.078 * sh_s, +0.090, 0.272),
            p(+0.136 * sh_s, +0.020, 0.275),
        ]
        belt_n = [Vector((pt.x, pt.y + 0.08, 0.0)).normalized() for pt in belt_pts]
        parts.append(add_strap_ribbon(f"{tag}VestBelt", belt_pts, belt_n, 0.032, 0.010, mats["vest_trim"], col))
        chest_z_off = 0.024 * puff
    else:
        # Coat waist belt for WW1 / VVS unvested coats
        belt_pts = [
            p(-0.148 * sh_s, +0.012, 0.282),
            p(-0.088 * sh_s, +0.086, 0.280),
            p(0.0,           +0.096, 0.278),
            p(+0.088 * sh_s, +0.086, 0.280),
            p(+0.148 * sh_s, +0.012, 0.282),
        ]
        belt_n = [Vector((pt.x, pt.y + 0.08, 0.0)).normalized() for pt in belt_pts]
        parts.append(add_strap_ribbon(f"{tag}CoatBelt", belt_pts, belt_n, 0.044, 0.012, mats["harness"], col))
        chest_z_off = 0.0

    # --- 6. Harness Webbing & Quick-Release Buckle ---
    for side, s in (("L", -1.0), ("R", 1.0)):
        sh_pts = [
            p(s * 0.084 * sh_s, -0.162 - lean_off, 0.520),
            p(s * 0.094 * sh_s, -0.138 - lean_off, 0.586),
            p(s * 0.100 * sh_s, -0.048 - lean_off, 0.594),
            p(s * 0.104 * sh_s, +0.038 + chest_z_off * 0.5, 0.538),
            p(s * 0.102 * sh_s, +0.086 + chest_z_off, 0.440),
            p(s * 0.080 * sh_s, +0.102 + chest_z_off * 0.8, 0.352),
            p(s * 0.022 * sh_s, +0.112 + chest_z_off * 0.5, 0.285),
        ]
        sh_n = [
            Vector((0.0, -0.95, 0.30)).normalized(),
            Vector((0.0, -0.60, 0.80)).normalized(),
            Vector((0.0, +0.05, 0.99)).normalized(),
            Vector((s * 0.15, +0.65, 0.74)).normalized(),
            Vector((s * 0.15, +0.96, 0.22)).normalized(),
            Vector((s * 0.10, +0.98, 0.10)).normalized(),
            Vector((0.0, +1.0, 0.0)).normalized(),
        ]
        parts.append(add_strap_ribbon(f"{tag}HarnessShoulder_{side}", sh_pts, sh_n, 0.038, 0.007, mats["harness"], col))

    parts.append(add_ellipsoid(
        f"{tag}Buckle",
        p(0.0, +0.112 + chest_z_off * 0.6, 0.284),
        (0.032, 0.011, 0.028),
        mats["buckle"], col, u_segs=8, v_segs=6,
    ))

    # --- 7. Neck, Head, Helmet, Goggles & Optional Oxygen Mask ---
    parts.append(add_cylinder_part(
        f"{tag}Neck",
        p(0.0, -0.088 - lean_off, 0.595),
        p(0.0, -0.088 - lean_off, 0.678),
        0.054, 0.050, mats["skin"], col, segs=_seg(10, seg_scale, 8),
    ))
    parts.append(add_ellipsoid(
        f"{tag}Head",
        Vector((0.0, +0.002, +0.098)),
        (0.074, 0.092, 0.096),
        mats["skin"], col, u_segs=_seg(16, seg_scale, 10), v_segs=_seg(10, seg_scale, 8), xform_fn=head_to_local,
    ))
    parts.append(add_ellipsoid(
        f"{tag}Jaw",
        Vector((0.0, +0.022, +0.036)),
        (0.055, 0.064, 0.048),
        mats["skin"], col, u_segs=_seg(12, seg_scale, 8), v_segs=_seg(8, seg_scale, 6), xform_fn=head_to_local,
    ))
    if not mask_on:
        # Subtle sculpted nose bridge for crisp unmasked WW1 / Po-2 / A6M2 profile
        parts.append(add_ellipsoid(
            f"{tag}Nose",
            Vector((0.0, +0.092, +0.068)),
            (0.013, 0.020, 0.021),
            mats["skin"], col, u_segs=8, v_segs=6, xform_fn=head_to_local,
        ))

    # Helmet shell
    bm = bmesh.new()
    u_segs = _seg(22, seg_scale, 14)
    v_segs = _seg(12, seg_scale, 8)
    rings_h = []
    for iv in range(v_segs):
        t = iv / (v_segs - 1)
        phi = -0.52 + t * (math.pi * 0.5 + 0.52)
        cphi, sphi = math.cos(phi), math.sin(phi)
        ring = []
        for iu in range(u_segs):
            theta = iu * math.tau / u_segs
            x = math.sin(theta) * cphi * 0.082
            y_rad = 0.100 if math.cos(theta) < 0 else 0.096
            y = math.cos(theta) * cphi * y_rad
            z = sphi * 0.103 + 0.102
            front = max(0.0, math.cos(theta))
            if front > 0.32 and z < 0.153:
                pull = ((front - 0.32) / 0.68) ** 1.3
                if z > 0.130:
                    y += 0.003 * pull
                else:
                    y -= 0.036 * pull
            if abs(x) < 0.007 and z > 0.132:
                z += 0.0025
            ring.append(bm.verts.new(head_to_local(Vector((x, y, z)))))
        rings_h.append(ring)

    for r0, r1 in zip(rings_h, rings_h[1:]):
        for i in range(u_segs):
            j = (i + 1) % u_segs
            theta_mid = (i + 0.5) * math.tau / u_segs
            avg_z = 0.25 * (r0[i].co.z + r0[j].co.z + r1[i].co.z + r1[j].co.z) - head_pivot.z
            x_norm = math.sin(theta_mid)
            front = math.cos(theta_mid)
            aperture_top = 0.140 - 0.022 * (x_norm * x_norm)
            if front > 0.45 and avg_z < aperture_top:
                continue
            bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.solidify(bm, geom=list(bm.faces), thickness=0.004)
    mesh_h = bpy.data.meshes.new(f"{tag}Helmet")
    bm.to_mesh(mesh_h)
    bm.free()
    mesh_h.materials.append(mats["helmet"])
    for poly in mesh_h.polygons:
        poly.use_smooth = True
    obj_h = bpy.data.objects.new(f"{tag}Helmet", mesh_h)
    col.objects.link(obj_h)
    parts.append(obj_h)

    # Helmet brow/cheek trim (extra plush fur-lining for Type 98 IJN!)
    h_style = preset["helmet_style"]
    trim_r = 0.0115 if h_style == "type_98" else 0.0045
    trim_mat = mats["fur"] if h_style == "type_98" else mats["helmet_trim"]
    trim_pts = []
    n_trim = _seg(13, seg_scale, 9)
    for k in range(n_trim):
        ang = -1.04 + k * (2.08 / (n_trim - 1))
        x = math.sin(ang) * 0.072
        z = 0.084 + math.cos(ang) * 0.056
        y = 0.044 + math.cos(ang) * 0.040
        trim_pts.append(head_to_local(Vector((x, y, z))))
    parts.append(add_tube(f"{tag}HelmetTrim", trim_pts, trim_r, trim_mat, col, segs=_seg(8, seg_scale, 6)))

    # Ear cups / flaps
    cup_r0 = 0.031 if h_style in ("type_c", "lkpw101", "shl") else 0.025
    cup_len = 0.104 if h_style == "type_c" else 0.095
    for side, s in (("L", -1.0), ("R", 1.0)):
        parts.append(add_cylinder_part(
            f"{tag}EarCup_{side}",
            Vector((s * 0.074, -0.008, +0.084)),
            Vector((s * cup_len, -0.008, +0.084)),
            cup_r0, cup_r0 * 0.80, mats["earcup"], col, segs=_seg(12, seg_scale, 8), xform_fn=head_to_local,
        ))

    # Chin strap
    chin_pts = [
        head_to_local(Vector((-0.072, +0.010, +0.048))),
        head_to_local(Vector((-0.050, +0.024, +0.008))),
        head_to_local(Vector((0.0,    +0.028, -0.002))),
        head_to_local(Vector((+0.050, +0.024, +0.008))),
        head_to_local(Vector((+0.072, +0.010, +0.048))),
    ]
    parts.append(add_tube(f"{tag}ChinStrap", chin_pts, 0.006, mats["helmet_trim"], col, segs=6))

    # Goggles + bridge + elastic strap
    g_style = preset["goggle_style"]
    parts.extend(_build_goggle_eye(f"{tag}Goggle_L", -1.0, g_style, mats, col, head_to_local, seg_scale))
    parts.extend(_build_goggle_eye(f"{tag}Goggle_R", +1.0, g_style, mats, col, head_to_local, seg_scale))

    parts.append(add_ellipsoid(
        f"{tag}GoggleBridge",
        Vector((0.0, +0.099, +0.106)),
        (0.014, 0.011, 0.012),
        mats["helmet"], col, u_segs=8, v_segs=6, xform_fn=head_to_local,
    ))
    parts.append(add_cylinder_part(
        f"{tag}GoggleBridgeBar",
        Vector((-0.014, +0.105, +0.112)),
        Vector((+0.014, +0.105, +0.112)),
        0.0032, 0.0032, mats["goggle_bezel"], col, segs=6, xform_fn=head_to_local,
    ))

    gstrap_pts = []
    gstrap_n = []
    n_gs = _seg(13, seg_scale, 9)
    for k in range(n_gs):
        ang = -math.radians(104.0) + k * (math.radians(208.0) / (n_gs - 1))
        x = math.sin(ang) * 0.085
        y = -math.cos(ang) * 0.101
        z = 0.106 + 0.004 * math.cos(ang)
        gstrap_pts.append(head_to_local(Vector((x, y, z))))
        gstrap_n.append((head_rot @ Vector((math.sin(ang), -math.cos(ang), 0.0))).normalized())
    parts.append(add_strap_ribbon(f"{tag}GoggleStrap", gstrap_pts, gstrap_n, 0.019, 0.0045, mats["strap"], col))

    # Optional Oxygen Mask + Corrugated Hose
    if mask_on:
        n_mask = _seg(12, seg_scale, 8)
        mask_spec = [
            (Vector((0.0, +0.064, +0.056)), 0.050, 0.042, -0.20),
            (Vector((0.0, +0.088, +0.053)), 0.043, 0.036, -0.18),
            (Vector((0.0, +0.108, +0.047)), 0.032, 0.029, -0.15),
            (Vector((0.0, +0.120, +0.042)), 0.023, 0.023, -0.10),
        ]
        mask_rings = []
        for c, rx, rz, tilt in mask_spec:
            rot = Matrix.Rotation(tilt, 3, "X")
            ring = []
            for k in range(n_mask):
                a = k * math.tau / n_mask
                px = math.cos(a) * rx
                pz = math.sin(a) * rz * (1.14 if math.sin(a) > 0 else 0.94)
                ring.append(head_to_local(c + (rot @ Vector((px, 0.0, pz)))))
            mask_rings.append(ring)
        parts.append(add_loft(f"{tag}OxygenMask", mask_rings, mats["mask_rubber"], col))
        parts.append(add_cylinder_part(
            f"{tag}MaskMic",
            Vector((0.0, +0.116, +0.042)),
            Vector((0.0, +0.132, +0.038)),
            0.023, 0.021, mats["rubber_black"], col, segs=_seg(10, seg_scale, 8), xform_fn=head_to_local,
        ))
        for side, s in (("L", -1.0), ("R", 1.0)):
            mstrap = [
                head_to_local(Vector((s * 0.035, +0.096, +0.052))),
                head_to_local(Vector((s * 0.066, +0.066, +0.062))),
                head_to_local(Vector((s * 0.080, +0.030, +0.070))),
            ]
            parts.append(add_tube(f"{tag}MaskStrap_{side}", mstrap, 0.005, mats["strap"], col, segs=6))

        hose_ctrl = [
            head_to_local(Vector((0.0, +0.108, +0.020))),
            head_to_local(Vector((+0.008, +0.114, -0.014))),
            p(+0.024, +0.096 + chest_z_off * 0.4, 0.568),
            p(+0.058, +0.108 + chest_z_off * 0.8, 0.495),
            p(+0.106, +0.114 + chest_z_off * 0.9, 0.415),
            p(+0.152, +0.112 + chest_z_off * 0.6, 0.352),
            p(+0.190, +0.104 + chest_z_off * 0.3, 0.318),
        ]
        n_sub = _seg(20, seg_scale, 14)
        hose_pts = []
        for i in range(n_sub + 1):
            u = i / n_sub * (len(hose_ctrl) - 1)
            idx = min(int(u), len(hose_ctrl) - 2)
            f = u - idx
            p0 = hose_ctrl[max(0, idx - 1)]
            p1 = hose_ctrl[idx]
            p2 = hose_ctrl[idx + 1]
            p3 = hose_ctrl[min(len(hose_ctrl) - 1, idx + 2)]
            pt = 0.5 * (
                (2.0 * p1)
                + (-p0 + p2) * f
                + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * f * f
                + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * f * f * f
            )
            hose_pts.append(pt)
        parts.append(add_tube(f"{tag}OxygenHose", hose_pts, 0.014, mats["rubber_black"], col, segs=_seg(8, seg_scale, 6), corrugate_amp=0.14))

    # --- 8. Bake Crew Transform (scale around eye origin, yaw around Z, translate to eye_m + head_offset) ---
    world_pos = Vector(spec.eye_m) + Vector(spec.head_offset)
    xform = (
        Matrix.Translation(world_pos)
        @ Matrix.Rotation(math.radians(spec.yaw_deg), 4, "Z")
        @ Matrix.Scale(spec.scale, 4)
    )
    for obj in parts:
        obj.data.transform(xform)
        obj.data.update()

    return parts


def bake_vertex_ao(pilot_obj: bpy.types.Object, base_z: float | None = None) -> None:
    """Compute geometric raycast ambient occlusion into corner color attribute 'AO'."""
    mesh = pilot_obj.data
    mesh.calc_loop_triangles()
    verts = [pilot_obj.matrix_world @ v.co for v in mesh.vertices]
    tris = [tuple(t.vertices) for t in mesh.loop_triangles]
    bvh = BVHTree.FromPolygons(verts, tris, all_triangles=True)

    if base_z is None:
        base_z = min(v.z for v in verts) if verts else 0.0

    dirs = []
    golden = math.pi * (3.0 - math.sqrt(5.0))
    n_rays = 18
    for i in range(n_rays):
        y = 1.0 - (i / float(n_rays - 1)) * 2.0
        r = math.sqrt(max(0.0, 1.0 - y * y))
        th = golden * i
        dirs.append(Vector((math.cos(th) * r, y, math.sin(th) * r)).normalized())

    ao_per_vert = [1.0] * len(mesh.vertices)
    max_dist = 0.22
    rot3 = pilot_obj.matrix_world.to_3x3()
    for vi, v in enumerate(mesh.vertices):
        pt = verts[vi]
        n = (rot3 @ v.normal).normalized()
        hits = 0.0
        total = 0.0
        for d in dirs:
            nd = n.dot(d)
            if nd <= 0.05:
                continue
            total += nd
            loc, _, _, dist = bvh.ray_cast(pt + n * 0.0025, d, max_dist)
            if loc is not None:
                hits += nd * (1.0 - dist / max_dist) ** 0.7
        occ = hits / max(total, 1e-6)
        depth_shade = max(0.56, min(1.0, 0.60 + (pt.z - base_z) * 0.55))
        ao_per_vert[vi] = max(0.32, min(1.0, (1.0 - 0.56 * occ) * depth_shade))

    if "AO" in mesh.color_attributes:
        mesh.color_attributes.remove(mesh.color_attributes["AO"])
    col_attr = mesh.color_attributes.new(name="AO", type="BYTE_COLOR", domain="CORNER")
    for poly in mesh.polygons:
        for li in poly.loop_indices:
            vi = mesh.loops[li].vertex_index
            val = ao_per_vert[vi]
            col_attr.data[li].color = (val, val, val, 1.0)
