"""Build the seated 1944 RAF fighter pilot for the Spitfire LF Mk IX showcase.

100% original procedural Blender geometry (Protected, ADR-0015).
Historical 1944 RAF 2nd TAF fighter pilot kit (cross-checked against public-domain
IWM wartime photographs CL784, CNA1979, CNA2829, TR1539, CL552 and Auckland War
Memorial Museum CC BY 4.0 Type C helmet specimen AM 2013.50.1-1; see
`docs/art/aircraft-references.md`):
  - Type C brown leather flying helmet with chamois trim, stitched crown seams,
    protruding black rubber receiver ear cups, chin strap and goggle loops
  - Mk VIII flying goggles (RAF blue-grey painted brass frames, angled faceted
    teardrop chrome bezels & smoked-glass lenses, leather face cushion, khaki strap)
  - Type G olive-grey molded rubber oxygen mask with front Type 48 microphone
    housing, cheek harness straps, and corrugated black rubber oxygen hose
  - 1941-pattern Mae West life preserver (faded mustard-buff canvas vest with
    contoured flat-quilted chest lobes, padded neck yoke, inflation-tube pocket,
    and waist tie)
  - RAF blue-grey wool serge battledress tunic and trousers, cream silk scarf,
    dark brown leather gauntlet flying gloves, and 1941-pattern flying boots
  - 4-point pale khaki Sutton harness webbing over the Mae West with central
    triangular quick-release pin box

Exterior views only (hidden in cockpit view by AircraftVisual.SetCockpitView);
shown at LOD0 (0-160 m) and LOD1 (140-520 m), dropped at LOD2 (>520 m).
Budget: <= 8,000 triangles at LOD0, <= 2,500 triangles at LOD1.

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_spitfire_pilot.py
"""

from __future__ import annotations

import math
import os
import sys

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from aircraft_common import (  # noqa: E402
    export_glb,
    join_meshes,
    new_collection,
    reset_scene,
    uv_unwrap_all,
)

MAX_LOD0_TRIS = 8000
MAX_LOD1_TRIS = 2500

# Head orientation: subtle natural scan slightly port-forward; head raised slightly
# so occiput sits cleanly in front of the leather headrest (z=0.77..0.88) and eyes
# sit around z=0.755 (crown at z=0.868, ~97 mm clear below canopy crown z=0.965).
HEAD_PIVOT = Vector((0.0, -0.088, 0.652))
HEAD_YAW_DEG = 12.0
HEAD_PITCH_DEG = -2.0
HEAD_ROLL_DEG = 1.5
HEAD_ROT = Euler(
    (math.radians(HEAD_PITCH_DEG), math.radians(HEAD_ROLL_DEG), math.radians(HEAD_YAW_DEG)),
    "XYZ",
).to_matrix().to_4x4()


def head_to_world(pt: Vector) -> Vector:
    return HEAD_PIVOT + (HEAD_ROT @ pt)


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
    """Create a glTF-ready PBR material that multiplies baked vertex AO into Base Color."""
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


def create_materials() -> dict[str, bpy.types.Material]:
    # sRGB colours cross-checked against TR1539 (colour) and AM 2013.50.1-1 (colour)
    return {
        "battledress": make_pbr_mat("pilot_battledress", (0.21, 0.25, 0.30), roughness=0.90, specular=0.25),
        "mae_west": make_pbr_mat("pilot_mae_west", (0.72, 0.64, 0.42), roughness=0.86, specular=0.28),
        "mae_trim": make_pbr_mat("pilot_mae_trim", (0.58, 0.50, 0.32), roughness=0.88, specular=0.25),
        "scarf": make_pbr_mat("pilot_scarf", (0.80, 0.76, 0.66), roughness=0.74, specular=0.32),
        "harness": make_pbr_mat("pilot_harness", (0.61, 0.54, 0.40), roughness=0.88, specular=0.24),
        "brass": make_pbr_mat("pilot_brass", (0.72, 0.60, 0.34), roughness=0.34, metallic=0.86),
        "helmet_leather": make_pbr_mat("pilot_helmet_leather", (0.31, 0.23, 0.17), roughness=0.54, specular=0.45),
        "chamois": make_pbr_mat("pilot_chamois", (0.70, 0.62, 0.46), roughness=0.84, specular=0.25),
        "rubber_black": make_pbr_mat("pilot_rubber_black", (0.12, 0.125, 0.13), roughness=0.60, specular=0.44),
        "mask_rubber": make_pbr_mat("pilot_mask_rubber", (0.30, 0.29, 0.25), roughness=0.74, specular=0.32),
        "goggle_frame": make_pbr_mat("pilot_goggle_frame", (0.22, 0.33, 0.41), roughness=0.36, metallic=0.40),
        "chrome": make_pbr_mat("pilot_chrome", (0.78, 0.80, 0.82), roughness=0.20, metallic=0.92),
        "goggle_lens": make_pbr_mat(
            "pilot_goggle_lens", (0.11, 0.16, 0.19), roughness=0.05, metallic=0.22, specular=0.95, coat=1.0, coat_roughness=0.03
        ),
        "strap_khaki": make_pbr_mat("pilot_strap_khaki", (0.62, 0.55, 0.41), roughness=0.88, specular=0.22),
        "skin": make_pbr_mat("pilot_skin", (0.72, 0.54, 0.44), roughness=0.58, specular=0.38),
        "glove_leather": make_pbr_mat("pilot_glove_leather", (0.27, 0.18, 0.13), roughness=0.58, specular=0.42),
        "boot_leather": make_pbr_mat("pilot_boot_leather", (0.18, 0.14, 0.11), roughness=0.78, specular=0.30),
    }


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
    segs: int = 12,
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
        n_orth = (n - t * n.dot(t)).normalized()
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
    u_segs: int = 16,
    v_segs: int = 10,
    rot_mat: Matrix | None = None,
    xform_fn=None,
) -> bpy.types.Object:
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=u_segs, v_segments=v_segs, radius=1.0)
    rx, ry, rz = radii
    for v in bm.verts:
        p = Vector((v.co.x * rx, v.co.y * ry, v.co.z * rz))
        if rot_mat is not None:
            p = rot_mat @ p
        p = p + center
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
    segs: int = 14,
    xform_fn=None,
    smooth: bool = True,
) -> bpy.types.Object:
    axis = p1 - p0
    length = axis.length
    mid = (p0 + p1) * 0.5
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segs,
        radius1=r0,
        radius2=r1,
        depth=length,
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
# Body & Kit Builders
# ---------------------------------------------------------------------------


def build_torso_and_legs(mats: dict[str, bpy.types.Material], col: bpy.types.Collection) -> list[bpy.types.Object]:
    parts = []

    # Seated pelvis & torso leaning back ~10 deg against the seat back
    torso_spec = [
        (Vector((0.0, -0.025, 0.162)), 0.145, 0.115, 0.04, 0.88, 1.04, 0.01),
        (Vector((0.0, -0.032, 0.220)), 0.155, 0.122, 0.10, 0.85, 1.02, 0.015),
        (Vector((0.0, -0.052, 0.295)), 0.150, 0.114, 0.14, 0.82, 1.00, 0.018),
        (Vector((0.0, -0.072, 0.375)), 0.168, 0.118, 0.16, 0.80, 1.04, 0.018),
        (Vector((0.0, -0.090, 0.455)), 0.188, 0.120, 0.17, 0.78, 1.02, 0.012),
        (Vector((0.0, -0.102, 0.525)), 0.200, 0.102, 0.16, 0.78, 0.96, 0.008),
        (Vector((0.0, -0.098, 0.568)), 0.132, 0.080, 0.12, 0.84, 0.92, 0.0),
        (Vector((0.0, -0.090, 0.598)), 0.070, 0.066, 0.05, 0.95, 0.98, 0.0),
    ]
    rings = [ellipse_ring(c, rx, ry, n=18, tilt_x=tx, squash_back=sb, squash_front=sf, wave_amp=wa)
             for (c, rx, ry, tx, sb, sf, wa) in torso_spec]
    parts.append(add_loft("PilotTorso", rings, mats["battledress"], col))

    # Cream silk aviator scarf with soft draped folds tucked into the V-neck collar
    scarf_rings = [
        ellipse_ring(Vector((0.0, -0.068, 0.548)), 0.082, 0.072, n=18, tilt_x=0.22, squash_front=1.18, wave_amp=0.05, wave_freq=5),
        ellipse_ring(Vector((0.0, -0.078, 0.580)), 0.078, 0.074, n=18, tilt_x=0.12, squash_front=1.10, wave_amp=0.06, wave_freq=6),
        ellipse_ring(Vector((0.0, -0.084, 0.610)), 0.070, 0.070, n=18, tilt_x=0.06, squash_front=1.04, wave_amp=0.05, wave_freq=5),
        ellipse_ring(Vector((0.0, -0.086, 0.635)), 0.058, 0.060, n=18, tilt_x=0.02, squash_front=1.00, wave_amp=0.03, wave_freq=5),
    ]
    parts.append(add_loft("PilotScarf", scarf_rings, mats["scarf"], col))

    # Thighs, knees, calves, and 1941 flying boots reaching rudder pedals
    for side, s in (("L", -1.0), ("R", 1.0)):
        leg_pts = [
            Vector((s * 0.084, -0.018, 0.215)),
            Vector((s * 0.098, +0.075, 0.215)),
            Vector((s * 0.112, +0.165, 0.222)),
            Vector((s * 0.122, +0.255, 0.218)),
            Vector((s * 0.126, +0.315, 0.155)),
            Vector((s * 0.128, +0.365, 0.070)),
            Vector((s * 0.130, +0.415, -0.015)),
        ]
        leg_rad = [0.074, 0.070, 0.064, 0.058, 0.054, 0.048, 0.042]
        parts.append(add_tube(f"PilotLeg_{side}", leg_pts, leg_rad, mats["battledress"], col, segs=12, oval_x=1.05))
        boot_pts = [
            Vector((s * 0.130, +0.415, -0.015)),
            Vector((s * 0.130, +0.440, -0.075)),
            Vector((s * 0.130, +0.478, -0.070)),
        ]
        parts.append(add_tube(f"PilotBoot_{side}", boot_pts, [0.046, 0.048, 0.038], mats["boot_leather"], col, segs=10))

    # Left arm flowing smoothly out of the torso shoulder (no sphere-cylinder seam!), hand on throttle
    left_arm_pts = [
        Vector((-0.145, -0.098, 0.506)),  # originates cleanly inside upper torso
        Vector((-0.184, -0.088, 0.494)),  # deltoid curve
        Vector((-0.208, -0.042, 0.425)),  # upper arm
        Vector((-0.224, +0.032, 0.348)),  # elbow (clear of port sill!)
        Vector((-0.238, +0.128, 0.362)),  # mid forearm
        Vector((-0.248, +0.222, 0.388)),  # wrist cuff
    ]
    left_arm_r = [0.064, 0.062, 0.054, 0.047, 0.043, 0.037]
    parts.append(add_tube("PilotArm_L", left_arm_pts, left_arm_r, mats["battledress"], col, segs=14))

    l_glove_pts = [
        Vector((-0.248, +0.212, 0.384)),
        Vector((-0.254, +0.258, 0.398)),
        Vector((-0.258, +0.298, 0.408)),
        Vector((-0.252, +0.326, 0.400)),
    ]
    parts.append(add_tube("PilotGlove_L", l_glove_pts, [0.041, 0.035, 0.032, 0.024], mats["glove_leather"], col, segs=10, oval_x=0.88))

    # Right arm flowing smoothly out of the torso shoulder to the control stick spade grip
    right_arm_pts = [
        Vector((+0.145, -0.098, 0.506)),
        Vector((+0.182, -0.086, 0.494)),
        Vector((+0.204, -0.036, 0.422)),
        Vector((+0.200, +0.042, 0.334)),
        Vector((+0.142, +0.140, 0.320)),
        Vector((+0.080, +0.228, 0.328)),
    ]
    right_arm_r = [0.064, 0.062, 0.054, 0.047, 0.043, 0.037]
    parts.append(add_tube("PilotArm_R", right_arm_pts, right_arm_r, mats["battledress"], col, segs=14))

    r_glove_pts = [
        Vector((+0.086, +0.220, 0.326)),
        Vector((+0.060, +0.262, 0.334)),
        Vector((+0.036, +0.296, 0.340)),
        Vector((+0.012, +0.306, 0.332)),
    ]
    parts.append(add_tube("PilotGlove_R", r_glove_pts, [0.041, 0.035, 0.033, 0.025], mats["glove_leather"], col, segs=10, oval_x=0.88))

    return parts


def build_mae_west_and_harness(mats: dict[str, bpy.types.Material], col: bpy.types.Collection) -> list[bpy.types.Object]:
    """Build contoured 1941-pattern Mae West vest (flat-quilted lobes + yoke) and 4-point Sutton harness."""
    parts = []

    # 1. Contoured 1941-pattern Mae West chest panels (flatter waistcoat profile, NOT sausage tubes!)
    for side, s in (("L", -1.0), ("R", 1.0)):
        # Build flat-backed, gently puffed front vest panel wrapping cleanly over the chest
        rings = []
        stations = [
            # (x_center, y_front, z, half_width, thickness_y, yaw_deg, tilt_x)
            (s * 0.088, +0.082, 0.265, 0.060, 0.022, -s * 14.0, 0.10),  # waist hem
            (s * 0.098, +0.072, 0.340, 0.068, 0.032, -s * 16.0, 0.14),  # lower buoyancy lobe
            (s * 0.104, +0.052, 0.425, 0.070, 0.034, -s * 18.0, 0.18),  # main puffed breast lobe
            (s * 0.106, +0.018, 0.505, 0.064, 0.028, -s * 18.0, 0.28),  # upper chest
            (s * 0.102, -0.045, 0.562, 0.052, 0.024, -s * 10.0, 0.95),  # over shoulder
            (s * 0.088, -0.118, 0.576, 0.046, 0.022,  s * 15.0, 1.45),  # merges into rear collar
        ]
        n = 12
        for xc, yf, z, hw, th, ydeg, tx in stations:
            rot = Matrix.Rotation(math.radians(ydeg), 3, "Z") @ Matrix.Rotation(tx, 3, "X")
            ctr = Vector((xc, yf, z))
            ring = []
            for k in range(n):
                a = k * math.tau / n
                # Superellipse flattened pillow cross-section
                ca, sa = math.cos(a), math.sin(a)
                lx = math.copysign(abs(ca) ** 0.72, ca) * hw
                ly = math.copysign(abs(sa) ** 0.72, sa) * th
                ring.append(ctr + (rot @ Vector((lx, ly, 0.0))))
            rings.append(ring)
        parts.append(add_loft(f"MaeWestVest_{side}", rings, mats["mae_west"], col))

    # 2. Flat padded horseshoe rear neck yoke wrapping cleanly behind the collar (y >= -0.175, clear of headrest)
    yoke_pts = [
        Vector((-0.096, -0.105, 0.574)),
        Vector((-0.072, -0.148, 0.588)),
        Vector((0.0,    -0.165, 0.594)),
        Vector((+0.072, -0.148, 0.588)),
        Vector((+0.096, -0.105, 0.574)),
    ]
    parts.append(add_tube("MaeWestCollar", yoke_pts, [0.032, 0.034, 0.036, 0.034, 0.032], mats["mae_west"], col, segs=12, oval_x=0.68))

    # 3. Waist tie strap & port inflation-tube pocket
    belt_pts = [
        Vector((-0.142, +0.022, 0.275)),
        Vector((-0.082, +0.092, 0.272)),
        Vector((0.0,    +0.105, 0.270)),
        Vector((+0.082, +0.092, 0.272)),
        Vector((+0.142, +0.022, 0.275)),
    ]
    belt_n = [Vector((p.x, p.y + 0.08, 0.0)).normalized() for p in belt_pts]
    parts.append(add_strap_ribbon("MaeWestBelt", belt_pts, belt_n, 0.032, 0.010, mats["mae_trim"], col))

    parts.append(add_ellipsoid(
        "MaeWestPocket",
        Vector((-0.108, +0.085, 0.425)),
        (0.024, 0.012, 0.044),
        mats["mae_trim"],
        col,
        u_segs=10,
        v_segs=6,
    ))

    # 4. 4-point Sutton harness webbing riding cleanly ON TOP of the Mae West lobes (zero Z-fighting)
    for side, s in (("L", -1.0), ("R", 1.0)):
        sh_pts = [
            Vector((s * 0.088, -0.168, 0.520)),  # tucked cleanly down behind Mae West collar into seat back
            Vector((s * 0.098, -0.142, 0.586)),  # rises over rear shoulder edge
            Vector((s * 0.104, -0.048, 0.594)),  # top of shoulder clearly above Mae West
            Vector((s * 0.108, +0.042, 0.538)),  # upper chest proud of Mae West
            Vector((s * 0.106, +0.098, 0.440)),  # front of Mae West chest lobe
            Vector((s * 0.084, +0.114, 0.352)),  # angling in toward buckle
            Vector((s * 0.022, +0.122, 0.285)),  # meets central pin box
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
        parts.append(add_strap_ribbon(f"SuttonShoulder_{side}", sh_pts, sh_n, 0.042, 0.007, mats["harness"], col))

        lap_pts = [
            Vector((s * 0.148, -0.028, 0.220)),
            Vector((s * 0.125, +0.062, 0.258)),
            Vector((s * 0.072, +0.108, 0.276)),
            Vector((s * 0.018, +0.118, 0.282)),
        ]
        lap_n = [
            Vector((s * 0.8, 0.4, 0.4)).normalized(),
            Vector((s * 0.4, 0.7, 0.55)).normalized(),
            Vector((s * 0.2, 0.9, 0.35)).normalized(),
            Vector((0.0, 0.98, 0.18)).normalized(),
        ]
        parts.append(add_strap_ribbon(f"SuttonLap_{side}", lap_pts, lap_n, 0.042, 0.007, mats["harness"], col))

    # Central Sutton quick-release brass plate & locking pin
    parts.append(add_ellipsoid("SuttonBucklePlate", Vector((0.0, +0.124, 0.284)), (0.034, 0.011, 0.030), mats["brass"], col, u_segs=10, v_segs=6))
    parts.append(add_cylinder_part(
        "SuttonReleasePin",
        Vector((0.0, +0.126, 0.284)),
        Vector((0.0, +0.142, 0.284)),
        0.0075, 0.0055, mats["chrome"], col, segs=8,
    ))

    return parts


def build_mk8_goggle_eye(
    name_prefix: str,
    side_sign: float,
    mats: dict[str, bpy.types.Material],
    col: bpy.types.Collection,
) -> list[bpy.types.Object]:
    """Build one authentic angled trapezoidal/teardrop Mk VIII goggle frame + bezel + flat-ish lens."""
    # 2D teardrop/trapezoid contour in goggle-local XZ plane (x outward from nose bridge, z up)
    # Narrower/rounder near nose bridge, wider/taller laterally with angled lower cheek cutout
    contour_2d = [
        (-0.022, +0.012),  # inner-top (bridge)
        (-0.004, +0.019),  # top-inner
        (+0.015, +0.018),  # top-outer
        (+0.028, +0.010),  # outer-upper corner
        (+0.030, -0.005),  # outer-lower
        (+0.020, -0.018),  # bottom-outer
        (+0.002, -0.019),  # bottom-mid
        (-0.014, -0.013),  # bottom-inner
        (-0.024, -0.002),  # inner-mid
    ]
    if side_sign < 0:
        contour_2d = [(-x, z) for (x, z) in reversed(contour_2d)]

    g_rot = Matrix.Rotation(-side_sign * math.radians(20.0), 3, "Z") @ Matrix.Rotation(math.radians(-6.0), 3, "X")
    g_ctr = Vector((side_sign * 0.035, +0.094, +0.114))

    def to_head(x2: float, y_depth: float, z2: float) -> Vector:
        # Subtle outward convex wrap along outer edge
        return head_to_world(g_ctr + (g_rot @ Vector((x2, y_depth, z2))))

    out = []

    # 1. Dark brown leather face cushion backing
    cush_rings = [
        [to_head(x * 1.12, -0.014, z * 1.12) for (x, z) in contour_2d],
        [to_head(x * 1.16, -0.006, z * 1.16) for (x, z) in contour_2d],
        [to_head(x * 1.06, +0.002, z * 1.06) for (x, z) in contour_2d],
    ]
    out.append(add_loft(f"{name_prefix}_Cushion", cush_rings, mats["helmet_leather"], col, cap_start=True, cap_end=False))

    # 2. RAF blue-grey painted brass Mk VIII outer frame housing
    frame_rings = [
        [to_head(x * 1.08, -0.002, z * 1.08) for (x, z) in contour_2d],
        [to_head(x * 1.06, +0.010, z * 1.06) for (x, z) in contour_2d],
        [to_head(x * 0.94, +0.012, z * 0.94) for (x, z) in contour_2d],
    ]
    out.append(add_loft(f"{name_prefix}_Frame", frame_rings, mats["goggle_frame"], col, cap_start=False, cap_end=False, smooth=False))

    # 3. Thin bright chrome bezel rim holding the angled glass pane
    bezel_rings = [
        [to_head(x * 0.96, +0.010, z * 0.96) for (x, z) in contour_2d],
        [to_head(x * 0.94, +0.014, z * 0.94) for (x, z) in contour_2d],
        [to_head(x * 0.86, +0.014, z * 0.86) for (x, z) in contour_2d],
    ]
    out.append(add_loft(f"{name_prefix}_Bezel", bezel_rings, mats["chrome"], col, cap_start=False, cap_end=False, smooth=False))

    # 4. Slightly faceted / flat smoked anti-glare glass lens (recessed cleanly inside bezel)
    lens_rings = [
        [to_head(x * 0.88, +0.012, z * 0.88) for (x, z) in contour_2d],
        [to_head(x * 0.45, +0.0145, z * 0.45) for (x, z) in contour_2d],
    ]
    out.append(add_loft(f"{name_prefix}_Lens", lens_rings, mats["goggle_lens"], col, cap_start=False, cap_end=True, smooth=True))

    return out


def build_head_helmet_goggles_mask(mats: dict[str, bpy.types.Material], col: bpy.types.Collection) -> list[bpy.types.Object]:
    parts = []

    # Neck connecting torso collar to head pivot
    parts.append(add_cylinder_part(
        "PilotNeck",
        Vector((0.0, -0.088, 0.595)),
        Vector((0.0, -0.088, 0.680)),
        0.055, 0.051, mats["skin"], col, segs=12,
    ))

    # 1. Head / Face (natural human cranium proportion — fuller back, rounder crown, jaw)
    parts.append(add_ellipsoid(
        "PilotHead",
        Vector((0.0, +0.002, +0.100)),
        (0.075, 0.094, 0.098),
        mats["skin"],
        col,
        u_segs=18,
        v_segs=12,
        xform_fn=head_to_world,
    ))
    parts.append(add_ellipsoid(
        "PilotJaw",
        Vector((0.0, +0.022, +0.036)),
        (0.056, 0.066, 0.050),
        mats["skin"],
        col,
        u_segs=14,
        v_segs=8,
        xform_fn=head_to_world,
    ))

    # 2. Type C Leather Flying Helmet: rounder crown (less egg-shaped!), smooth curved brow & cheek opening
    bm = bmesh.new()
    u_segs = 28
    v_segs = 14
    rings_h = []
    for iv in range(v_segs):
        t = iv / (v_segs - 1)
        phi = -0.52 + t * (math.pi * 0.5 + 0.52)
        cphi, sphi = math.cos(phi), math.sin(phi)
        ring = []
        for iu in range(u_segs):
            theta = iu * math.tau / u_segs  # 0 = +Y front, pi = -Y rear occiput
            x = math.sin(theta) * cphi * 0.084
            # Fuller occiput at back, snug brow in front
            y_rad = 0.102 if math.cos(theta) < 0 else 0.098
            y = math.cos(theta) * cphi * y_rad
            z = sphi * 0.106 + 0.104
            # Smooth brow/cheek cut curving neatly around Mk VIII goggles
            front = max(0.0, math.cos(theta))
            if front > 0.32 and z < 0.155:
                pull = ((front - 0.32) / 0.68) ** 1.3
                if z > 0.132:
                    # Smooth arched brow above goggles
                    y += 0.003 * pull
                else:
                    y -= 0.036 * pull
            # Subtle Type C crown seam welt
            if abs(x) < 0.007 and z > 0.135:
                z += 0.0025
            ring.append(bm.verts.new(head_to_world(Vector((x, y, z)))))
        rings_h.append(ring)

    for r0, r1 in zip(rings_h, rings_h[1:]):
        for i in range(u_segs):
            j = (i + 1) % u_segs
            theta_mid = (i + 0.5) * math.tau / u_segs
            # Smooth oval face aperture: wider at cheeks, arched smoothly at brow (z ~ 0.142)
            # Local coords approximation from theta and ring z
            avg_z = 0.25 * (r0[i].co.z + r0[j].co.z + r1[i].co.z + r1[j].co.z) - HEAD_PIVOT.z
            x_norm = math.sin(theta_mid)
            front = math.cos(theta_mid)
            # Elliptical face opening boundary
            aperture_top = 0.142 - 0.022 * (x_norm * x_norm)
            if front > 0.45 and avg_z < aperture_top:
                continue
            bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.solidify(bm, geom=list(bm.faces), thickness=0.004)
    mesh_h = bpy.data.meshes.new("TypeCHelmet")
    bm.to_mesh(mesh_h)
    bm.free()
    mesh_h.materials.append(mats["helmet_leather"])
    for poly in mesh_h.polygons:
        poly.use_smooth = True
    obj_h = bpy.data.objects.new("TypeCHelmet", mesh_h)
    col.objects.link(obj_h)
    parts.append(obj_h)

    # Flush chamois lining bead tucked tightly inside the helmet brow/cheek edge
    trim_pts = []
    for k in range(15):
        ang = -1.02 + k * (2.04 / 14.0)
        x = math.sin(ang) * 0.072
        z = 0.086 + math.cos(ang) * 0.054
        y = 0.044 + math.cos(ang) * 0.040
        trim_pts.append(head_to_world(Vector((x, y, z))))
    parts.append(add_tube("HelmetChamoisTrim", trim_pts, 0.0040, mats["chamois"], col, segs=8))

    # Black rubber receiver ear cups (protruding left & right)
    for side, s in (("L", -1.0), ("R", 1.0)):
        parts.append(add_cylinder_part(
            f"HelmetEarCup_{side}",
            Vector((s * 0.075, -0.008, +0.086)),
            Vector((s * 0.108, -0.008, +0.086)),
            0.032, 0.026, mats["rubber_black"], col, segs=16, xform_fn=head_to_world,
        ))
        parts.append(add_ellipsoid(
            f"HelmetEarCap_{side}",
            Vector((s * 0.106, -0.008, +0.086)),
            (0.009, 0.025, 0.025),
            mats["rubber_black"],
            col,
            u_segs=12,
            v_segs=6,
            xform_fn=head_to_world,
        ))
        # Press stud on helmet cheek tab
        parts.append(add_ellipsoid(
            f"HelmetSnap_{side}",
            Vector((s * 0.080, +0.036, +0.072)),
            (0.005, 0.007, 0.007),
            mats["brass"],
            col,
            u_segs=8,
            v_segs=6,
            xform_fn=head_to_world,
        ))

    # Chin strap beneath jaw
    chin_pts = [
        head_to_world(Vector((-0.074, +0.010, +0.050))),
        head_to_world(Vector((-0.052, +0.024, +0.008))),
        head_to_world(Vector((0.0,    +0.028, -0.004))),
        head_to_world(Vector((+0.052, +0.024, +0.008))),
        head_to_world(Vector((+0.074, +0.010, +0.050))),
    ]
    parts.append(add_tube("HelmetChinStrap", chin_pts, 0.0065, mats["chamois"], col, segs=6))

    # 3. Authentic angled Mk VIII Flying Goggles (left & right lenses + bridge + khaki strap)
    parts.extend(build_mk8_goggle_eye("Mk8_L", -1.0, mats, col))
    parts.extend(build_mk8_goggle_eye("Mk8_R", +1.0, mats, col))

    # Leather nose-bridge pad & chrome hinge bar
    parts.append(add_ellipsoid(
        "Mk8Bridge",
        Vector((0.0, +0.100, +0.114)),
        (0.014, 0.011, 0.013),
        mats["helmet_leather"],
        col,
        u_segs=10,
        v_segs=6,
        xform_fn=head_to_world,
    ))
    parts.append(add_cylinder_part(
        "Mk8BridgeBar",
        Vector((-0.014, +0.107, +0.120)),
        Vector((+0.014, +0.107, +0.120)),
        0.0032, 0.0032, mats["chrome"], col, segs=8, xform_fn=head_to_world,
    ))

    # Khaki elastic goggle strap wrapping snugly around helmet back
    gstrap_pts = []
    gstrap_n = []
    for k in range(15):
        ang = -math.radians(104.0) + k * (math.radians(208.0) / 14.0)
        x = math.sin(ang) * 0.087
        y = -math.cos(ang) * 0.103
        z = 0.114 + 0.004 * math.cos(ang)
        gstrap_pts.append(head_to_world(Vector((x, y, z))))
        gstrap_n.append((HEAD_ROT @ Vector((math.sin(ang), -math.cos(ang), 0.0))).normalized())
    parts.append(add_strap_ribbon("Mk8GoggleStrap", gstrap_pts, gstrap_n, 0.020, 0.0045, mats["strap_khaki"], col))

    # 4. Type G Molded Rubber Oxygen Mask (snugger, rounder cup hugging nose & chin — no beak!)
    mask_rings = []
    mask_spec = [
        (Vector((0.0, +0.064, +0.058)), 0.052, 0.044, -0.20),
        (Vector((0.0, +0.090, +0.055)), 0.045, 0.038, -0.18),
        (Vector((0.0, +0.110, +0.049)), 0.034, 0.031, -0.15),
        (Vector((0.0, +0.122, +0.044)), 0.024, 0.024, -0.10),
    ]
    for c, rx, rz, tilt in mask_spec:
        ring = []
        rot = Matrix.Rotation(tilt, 3, "X")
        for k in range(14):
            a = k * math.tau / 14
            px = math.cos(a) * rx
            pz = math.sin(a) * rz * (1.14 if math.sin(a) > 0 else 0.94)
            ring.append(head_to_world(c + (rot @ Vector((px, 0.0, pz)))))
        mask_rings.append(ring)
    parts.append(add_loft("TypeGOxygenMask", mask_rings, mats["mask_rubber"], col))

    # Front black circular Type 48 microphone housing
    parts.append(add_cylinder_part(
        "MaskMicHousing",
        Vector((0.0, +0.118, +0.044)),
        Vector((0.0, +0.134, +0.040)),
        0.024, 0.022, mats["rubber_black"], col, segs=14, xform_fn=head_to_world,
    ))

    # Mask side harness straps clipping to helmet cheek tabs
    for side, s in (("L", -1.0), ("R", 1.0)):
        mstrap = [
            head_to_world(Vector((s * 0.036, +0.098, +0.054))),
            head_to_world(Vector((s * 0.068, +0.068, +0.064))),
            head_to_world(Vector((s * 0.082, +0.032, +0.072))),
        ]
        parts.append(add_tube(f"MaskHarness_{side}", mstrap, 0.005, mats["strap_khaki"], col, segs=6))

    # 5. Corrugated Black Rubber Oxygen Hose descending smoothly from under mask chin across chest
    hose_ctrl = [
        head_to_world(Vector((0.0, +0.110, +0.022))),
        head_to_world(Vector((+0.008, +0.116, -0.014))),
        Vector((+0.026, +0.098, 0.568)),
        Vector((+0.062, +0.112, 0.495)),
        Vector((+0.112, +0.118, 0.415)),
        Vector((+0.162, +0.118, 0.352)),
        Vector((+0.205, +0.110, 0.318)),
    ]
    hose_pts = []
    n_sub = 24
    for i in range(n_sub + 1):
        u = i / n_sub * (len(hose_ctrl) - 1)
        idx = min(int(u), len(hose_ctrl) - 2)
        f = u - idx
        p0 = hose_ctrl[max(0, idx - 1)]
        p1 = hose_ctrl[idx]
        p2 = hose_ctrl[idx + 1]
        p3 = hose_ctrl[min(len(hose_ctrl) - 1, idx + 2)]
        p = 0.5 * (
            (2.0 * p1)
            + (-p0 + p2) * f
            + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * f * f
            + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * f * f * f
        )
        hose_pts.append(p)
    parts.append(add_tube("OxygenHose", hose_pts, 0.015, mats["rubber_black"], col, segs=10, corrugate_amp=0.14))

    return parts


def bake_vertex_ao(pilot_obj: bpy.types.Object) -> None:
    """Compute geometric raycast ambient occlusion into vertex color layer 'AO'."""
    mesh = pilot_obj.data
    mesh.calc_loop_triangles()
    verts = [pilot_obj.matrix_world @ v.co for v in mesh.vertices]
    tris = [tuple(t.vertices) for t in mesh.loop_triangles]
    bvh = BVHTree.FromPolygons(verts, tris, all_triangles=True)

    dirs = []
    golden = math.pi * (3.0 - math.sqrt(5.0))
    n_rays = 20
    for i in range(n_rays):
        y = 1.0 - (i / float(n_rays - 1)) * 2.0
        r = math.sqrt(max(0.0, 1.0 - y * y))
        th = golden * i
        dirs.append(Vector((math.cos(th) * r, y, math.sin(th) * r)).normalized())

    ao_per_vert = [1.0] * len(mesh.vertices)
    max_dist = 0.22
    for vi, v in enumerate(mesh.vertices):
        p = verts[vi]
        n = (pilot_obj.matrix_world.to_3x3() @ v.normal).normalized()
        hits = 0.0
        total = 0.0
        for d in dirs:
            nd = n.dot(d)
            if nd <= 0.05:
                continue
            total += nd
            loc, _, _, dist = bvh.ray_cast(p + n * 0.0025, d, max_dist)
            if loc is not None:
                hits += nd * (1.0 - dist / max_dist) ** 0.7
        occ = hits / max(total, 1e-6)
        depth_shade = max(0.56, min(1.0, 0.60 + (p.z - 0.10) * 0.55))
        ao_val = max(0.32, min(1.0, (1.0 - 0.56 * occ) * depth_shade))
        ao_per_vert[vi] = ao_val

    if "AO" in mesh.color_attributes:
        mesh.color_attributes.remove(mesh.color_attributes["AO"])
    col_attr = mesh.color_attributes.new(name="AO", type="BYTE_COLOR", domain="CORNER")
    for poly in mesh.polygons:
        for li in poly.loop_indices:
            vi = mesh.loops[li].vertex_index
            v = ao_per_vert[vi]
            col_attr.data[li].color = (v, v, v, 1.0)


def verify_clearance(pilot_obj: bpy.types.Object, lod0_glb: str, cockpit_glb: str) -> dict[str, float]:
    pilot_pts = [pilot_obj.matrix_world @ v.co for v in pilot_obj.data.vertices]
    lo = Vector((min(p.x for p in pilot_pts), min(p.y for p in pilot_pts), min(p.z for p in pilot_pts)))
    hi = Vector((max(p.x for p in pilot_pts), max(p.y for p in pilot_pts), max(p.z for p in pilot_pts)))

    tmp_scene = bpy.data.scenes.new("ClearanceCheck")
    prev_scene = bpy.context.window.scene
    bpy.context.window.scene = tmp_scene
    bpy.ops.import_scene.gltf(filepath=lod0_glb)

    canopy = tmp_scene.objects.get("Canopy")
    canopy_min_clear = 999.0
    canopy_outside = 0
    if canopy is not None:
        canopy.data.calc_loop_triangles()
        c_verts = [canopy.matrix_world @ v.co for v in canopy.data.vertices]
        c_tris = [tuple(t.vertices) for t in canopy.data.loop_triangles]
        c_bvh = BVHTree.FromPolygons(c_verts, c_tris, all_triangles=True)
        for p in pilot_pts:
            if p.z > 0.50:
                _, _, _, dist = c_bvh.find_nearest(p)
                canopy_min_clear = min(canopy_min_clear, dist)
                if p.z > 0.960 or abs(p.x) > 0.340:
                    canopy_outside += 1

    head_rear_y = min((p.y for p in pilot_pts if p.z > 0.68), default=0.0)
    headrest_gap_mm = (head_rear_y - (-0.198)) * 1000.0
    crown_z = max(p.z for p in pilot_pts)
    crown_gap_mm = (0.965 - crown_z) * 1000.0

    hero_glazing_min_mm = 999.0
    if os.path.exists(cockpit_glb):
        before = set(tmp_scene.objects)
        bpy.ops.import_scene.gltf(filepath=cockpit_glb)
        for obj in set(tmp_scene.objects) - before:
            if obj.type == "MESH" and obj.name in ("HoodPane", "ArmourPane", "QuarterPanes", "ReflectorPane"):
                obj.data.calc_loop_triangles()
                verts = [obj.matrix_world @ v.co for v in obj.data.vertices]
                tris = [tuple(t.vertices) for t in obj.data.loop_triangles]
                bvh = BVHTree.FromPolygons(verts, tris, all_triangles=True)
                for p in pilot_pts:
                    _, _, _, dist = bvh.find_nearest(p)
                    hero_glazing_min_mm = min(hero_glazing_min_mm, dist * 1000.0)

    bpy.context.window.scene = prev_scene
    bpy.data.scenes.remove(tmp_scene)

    stats = {
        "min_x": lo.x, "max_x": hi.x,
        "min_y": lo.y, "max_y": hi.y,
        "min_z": lo.z, "max_z": hi.z,
        "canopy_min_clear_mm": canopy_min_clear * 1000.0,
        "canopy_outside_verts": canopy_outside,
        "crown_gap_mm": crown_gap_mm,
        "headrest_gap_mm": headrest_gap_mm,
        "hero_glazing_min_mm": hero_glazing_min_mm,
    }
    print(
        f"[pilot] bounds=({lo.x:+.3f}..{hi.x:+.3f}, {lo.y:+.3f}..{hi.y:+.3f}, {lo.z:+.3f}..{hi.z:+.3f}) "
        f"canopy_clear={stats['canopy_min_clear_mm']:.1f}mm crown_gap={crown_gap_mm:.1f}mm "
        f"headrest_gap={headrest_gap_mm:.1f}mm hero_glazing_clear={hero_glazing_min_mm:.1f}mm "
        f"outside={canopy_outside}"
    )
    if canopy_outside > 0 or crown_gap_mm < 50.0 or canopy_min_clear < 0.015 or headrest_gap_mm < 2.0:
        raise RuntimeError(f"Pilot clearance check failed: {stats}")
    return stats


def render_diagnostics(pilot_obj: bpy.types.Object, lod0_glb: str, out_dir: str) -> None:
    os.makedirs(out_dir, exist_ok=True)
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=lod0_glb)
    imported = list(set(bpy.data.objects) - before)
    canopy = bpy.data.objects.get("Canopy")
    if canopy:
        canopy.hide_render = True

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x = 960
    scene.render.resolution_y = 640
    scene.render.image_settings.file_format = "PNG"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "MATERIAL"
    scene.display.shading.show_shadows = True
    scene.display.shading.show_cavity = True

    views = [
        ("pilot_diag_port.png", Vector((-1.10, 0.85, 1.12)), Vector((0.0, -0.02, 0.62))),
        ("pilot_diag_stbd.png", Vector((+1.10, 0.85, 1.12)), Vector((0.0, -0.02, 0.62))),
    ]
    cam_data = bpy.data.cameras.new("DiagCam")
    cam_data.lens = 58.0
    cam = bpy.data.objects.new("DiagCam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    for fname, loc, tgt in views:
        cam.location = loc
        cam.rotation_euler = (tgt - loc).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = os.path.join(out_dir, fname)
        bpy.ops.render.render(write_still=True)

    bpy.data.objects.remove(cam, do_unlink=True)
    for obj in imported:
        if obj.name in bpy.data.objects:
            bpy.data.objects.remove(obj, do_unlink=True)


def main() -> None:
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    source_dir = os.path.join(root, "art", "aircraft", "spitfire-mk9")
    model_dir = os.path.join(root, "game", "assets", "aircraft", "spitfire-mk9", "model")
    lod0_glb = os.path.join(model_dir, "spitfire-mk9_lod0.glb")
    cockpit_glb = os.path.join(model_dir, "spitfire-mk9_cockpit.glb")

    reset_scene()
    col = new_collection("PILOT")
    mats = create_materials()

    parts = []
    parts.extend(build_torso_and_legs(mats, col))
    parts.extend(build_mae_west_and_harness(mats, col))
    parts.extend(build_head_helmet_goggles_mask(mats, col))

    pilot = join_meshes("Pilot", parts, col)
    uv_unwrap_all([pilot])
    bake_vertex_ao(pilot)

    pilot.data.calc_loop_triangles()
    lod0_tris = len(pilot.data.loop_triangles)
    print(f"[pilot] LOD0 triangles: {lod0_tris} (budget <= {MAX_LOD0_TRIS})")
    if lod0_tris > MAX_LOD0_TRIS:
        raise RuntimeError(f"Pilot LOD0 tris {lod0_tris} exceeds budget {MAX_LOD0_TRIS}")

    verify_clearance(pilot, lod0_glb, cockpit_glb)

    bpy.context.scene["aircraft_id"] = "spitfire-mk9"
    bpy.context.scene["asset_role"] = "exterior_pilot"
    bpy.context.preferences.filepaths.save_version = 0
    blend_path = os.path.join(source_dir, "spitfire-mk9_pilot.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)

    out_lod0 = os.path.join(model_dir, "spitfire-mk9_pilot.glb")
    export_glb(out_lod0, [pilot])
    print(f"Wrote {out_lod0} ({lod0_tris} tris, {os.path.getsize(out_lod0) // 1024} KB)")

    diag_dir = os.path.expanduser("~/.cache/iron-skies/agy-spitfire/r3")
    render_diagnostics(pilot, lod0_glb, diag_dir)

    mod = pilot.modifiers.new("PilotLod1", "DECIMATE")
    mod.ratio = min(0.35, (MAX_LOD1_TRIS - 100) / max(1, lod0_tris))
    mod.use_collapse_triangulate = True
    bpy.context.view_layer.objects.active = pilot
    bpy.ops.object.modifier_apply(modifier=mod.name)
    pilot.data.calc_loop_triangles()
    lod1_tris = len(pilot.data.loop_triangles)
    out_lod1 = os.path.join(model_dir, "spitfire-mk9_pilot_lod1.glb")
    export_glb(out_lod1, [pilot])
    print(f"Wrote {out_lod1} ({lod1_tris} tris, {os.path.getsize(out_lod1) // 1024} KB)")
    if lod1_tris > MAX_LOD1_TRIS:
        raise RuntimeError(f"Pilot LOD1 tris {lod1_tris} exceeds budget {MAX_LOD1_TRIS}")


if __name__ == "__main__":
    main()
