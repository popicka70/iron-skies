"""Shared metric-scale colour-only PBR mesh builder for 1944 airfield assets.

Protected project-original tooling (ADR-0015).
Builds clean, validated low-poly Blender meshes in true real-world metres
(Z up, grade plane at Z = 0, +Y forward/north, +X right/east) with linear-
calibrated colour-only PBR materials and exports single-mesh GLBs.
"""

from __future__ import annotations

import math
from pathlib import Path

import bpy
from mathutils import Vector


def srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def srgb(r: float, g: float, b: float) -> tuple[float, float, float]:
    return (srgb_to_linear(r), srgb_to_linear(g), srgb_to_linear(b))


def material(
    name: str,
    srgb_color: tuple[float, float, float],
    roughness: float,
    metallic: float = 0.0,
    *,
    double_sided: bool = False,
):
    """Create a colour-only Principled BSDF material from calibrated sRGB values."""
    lin = srgb(*srgb_color)
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*lin, 1.0)
    mat.use_backface_culling = not double_sided
    mat.use_nodes = True
    shader = mat.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (*lin, 1.0)
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metallic
    return mat


class MeshBuilder:
    """Metric-scale multi-material mesh builder with flat/smooth face control."""

    def __init__(self) -> None:
        self.verts: list[tuple[float, float, float]] = []
        self.faces: list[tuple[int, ...]] = []
        self.materials: dict[object, int] = {}
        self.slots: list[int] = []
        self.smooth_faces: set[int] = set()
        self.face_uvs: list[tuple[tuple[float, float], ...] | None] = []

    def add(self, verts, faces, mat, *, smooth: bool = False, uvs=None) -> None:
        start = len(self.verts)
        self.verts.extend(tuple(float(c) for c in v) for v in verts)
        slot = self.materials.setdefault(mat, len(self.materials))
        for idx, face in enumerate(faces):
            if smooth:
                self.smooth_faces.add(len(self.faces))
            self.faces.append(tuple(start + i for i in face))
            self.slots.append(slot)
            if uvs is not None:
                self.face_uvs.append(tuple((float(u), float(v)) for u, v in uvs[idx]))
            else:
                self.face_uvs.append(None)

    def quad(self, v0, v1, v2, v3, mat, *, smooth: bool = False, uv=None) -> None:
        self.add(
            [v0, v1, v2, v3],
            [(0, 1, 2, 3)],
            mat,
            smooth=smooth,
            uvs=[uv] if uv is not None else None,
        )

    def prism(self, lower, upper, mat, *, cap_bottom: bool = True, cap_top: bool = True,
              smooth_sides: bool = False) -> None:
        n = len(lower)
        start = len(self.verts)
        self.verts.extend(tuple(float(c) for c in v) for v in lower)
        self.verts.extend(tuple(float(c) for c in v) for v in upper)
        slot = self.materials.setdefault(mat, len(self.materials))
        if cap_bottom:
            self.faces.append(tuple(start + i for i in reversed(range(n))))
            self.slots.append(slot)
            self.face_uvs.append(None)
        if cap_top:
            self.faces.append(tuple(start + n + i for i in range(n)))
            self.slots.append(slot)
            self.face_uvs.append(None)
        for i in range(n):
            j = (i + 1) % n
            if smooth_sides:
                self.smooth_faces.add(len(self.faces))
            self.faces.append((start + i, start + j, start + n + j, start + n + i))
            self.slots.append(slot)
            self.face_uvs.append(None)

    def box(
        self,
        cx: float,
        cy: float,
        z0: float,
        sx: float,
        sy: float,
        sz: float,
        mat,
        *,
        top_sx: float | None = None,
        top_sy: float | None = None,
        yaw_deg: float = 0.0,
        cap_bottom: bool = True,
        cap_top: bool = True,
    ) -> None:
        tsx = sx if top_sx is None else top_sx
        tsy = sy if top_sy is None else top_sy
        rad = math.radians(yaw_deg)
        ca, sa = math.cos(rad), math.sin(rad)

        def ring(z: float, w: float, l: float):
            pts = []
            for dx, dy in ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)):
                lx, ly = dx * w, dy * l
                pts.append((cx + lx * ca - ly * sa, cy + lx * sa + ly * ca, z))
            return pts

        self.prism(
            ring(z0, sx, sy),
            ring(z0 + sz, tsx, tsy),
            mat,
            cap_bottom=cap_bottom,
            cap_top=cap_top,
        )

    def cylinder(
        self,
        cx: float,
        cy: float,
        z0: float,
        z1: float,
        r0: float,
        r1: float,
        sides: int,
        mat,
        *,
        cap_bottom: bool = True,
        cap_top: bool = True,
        smooth: bool = True,
    ) -> None:
        lower = [
            (cx + r0 * math.cos(math.tau * i / sides), cy + r0 * math.sin(math.tau * i / sides), z0)
            for i in range(sides)
        ]
        upper = [
            (cx + r1 * math.cos(math.tau * i / sides), cy + r1 * math.sin(math.tau * i / sides), z1)
            for i in range(sides)
        ]
        self.prism(lower, upper, mat, cap_bottom=cap_bottom, cap_top=cap_top, smooth_sides=smooth)

    def beam(
        self,
        a: tuple[float, float, float],
        b: tuple[float, float, float],
        r0: float,
        mat,
        *,
        r1: float | None = None,
        sides: int = 6,
        cap_ends: bool = True,
        smooth: bool = True,
    ) -> None:
        va, vb = Vector(a), Vector(b)
        diff = vb - va
        if diff.length < 1e-6:
            return
        axis = diff.normalized()
        u = Vector((-axis.y, axis.x, 0.0))
        if u.length < 1e-5:
            u = Vector((1.0, 0.0, 0.0))
        else:
            u.normalize()
        v = axis.cross(u).normalized()
        r_end = r0 if r1 is None else r1

        def ring(p: Vector, rad: float):
            if sides == 4:
                return [
                    tuple(p + u * (dx * rad) + v * (dy * rad))
                    for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))
                ]
            return [
                tuple(p + (u * math.cos(math.tau * i / sides) + v * math.sin(math.tau * i / sides)) * rad)
                for i in range(sides)
            ]

        self.prism(
            ring(va, r0),
            ring(vb, r_end),
            mat,
            cap_bottom=cap_ends,
            cap_top=cap_ends,
            smooth_sides=smooth and sides > 4,
        )

    def wheel(
        self,
        cx: float,
        cy: float,
        cz: float,
        radius: float,
        width: float,
        mat,
        *,
        hub_mat=None,
        sides: int = 12,
    ) -> None:
        """Add a vehicle wheel with axle along local X."""
        a = (cx - width * 0.5, cy, cz)
        b = (cx + width * 0.5, cy, cz)
        self.beam(a, b, radius, mat, sides=sides, cap_ends=True, smooth=True)
        if hub_mat is not None:
            ha = (cx - width * 0.52, cy, cz)
            hb = (cx + width * 0.52, cy, cz)
            self.beam(ha, hb, radius * 0.48, hub_mat, sides=8, cap_ends=True, smooth=False)

    def gable_roof(
        self,
        cx: float,
        cy: float,
        z_eave: float,
        z_ridge: float,
        sx: float,
        sy: float,
        thickness: float,
        mat,
        *,
        ridge_along_y: bool = True,
    ) -> None:
        """Solid double-pitched gable roof slab with thickness."""
        hx, hy = sx * 0.5, sy * 0.5
        t = thickness
        if ridge_along_y:
            # Cross-section in X-Z, extruded along Y
            p_lower = [
                (cx - hx, cy - hy, z_eave),
                (cx, cy - hy, z_ridge),
                (cx + hx, cy - hy, z_eave),
                (cx + hx, cy - hy, z_eave + t),
                (cx, cy - hy, z_ridge + t),
                (cx - hx, cy - hy, z_eave + t),
            ]
            p_upper = [(x, cy + hy, z) for x, _, z in p_lower]
            self.prism(p_lower, p_upper, mat, cap_bottom=True, cap_top=True, smooth_sides=False)
        else:
            # Cross-section in Y-Z, extruded along X
            p_lower = [
                (cx - hx, cy - hy, z_eave),
                (cx - hx, cy, z_ridge),
                (cx - hx, cy + hy, z_eave),
                (cx - hx, cy + hy, z_eave + t),
                (cx - hx, cy, z_ridge + t),
                (cx - hx, cy - hy, z_eave + t),
            ]
            p_upper = [(cx + hx, y, z) for _, y, z in p_lower]
            self.prism(p_lower, p_upper, mat, cap_bottom=True, cap_top=True, smooth_sides=False)

    def arch_shell(
        self,
        cx: float,
        cy: float,
        z_base: float,
        span_x: float,
        length_y: float,
        height_z: float,
        thickness: float,
        segments: int,
        mat,
        *,
        inner_mat=None,
        smooth: bool = True,
        start_deg: float = 0.0,
        end_deg: float = 180.0,
    ) -> None:
        """Extruded barrel-vault / Nissen / Blister corrugated arch shell along Y."""
        rx = span_x * 0.5
        rz = height_z
        hy = length_y * 0.5
        outer_pts = []
        inner_pts = []
        for i in range(segments + 1):
            t = i / segments
            ang = math.radians(start_deg + (end_deg - start_deg) * t)
            # Go from +rx (0 deg) over top (90 deg) to -rx (180 deg)
            ca, sa = math.cos(ang), math.sin(ang)
            outer_pts.append((cx + rx * ca, z_base + rz * sa))
            inner_pts.append((cx + max(0.05, rx - thickness) * ca, z_base + max(0.05, rz - thickness) * sa))

        y0, y1 = cy - hy, cy + hy
        # Outer skin
        for i in range(segments):
            x0, z0 = outer_pts[i]
            x1, z1 = outer_pts[i + 1]
            self.quad((x0, y0, z0), (x0, y1, z0), (x1, y1, z1), (x1, y0, z1), mat, smooth=smooth)
        # Inner skin
        imat = inner_mat or mat
        for i in range(segments):
            x0, z0 = inner_pts[i]
            x1, z1 = inner_pts[i + 1]
            self.quad((x0, y0, z0), (x1, y0, z1), (x1, y1, z1), (x0, y1, z0), imat, smooth=smooth)
        # Front & back rim caps
        for i in range(segments):
            ox0, oz0 = outer_pts[i]
            ox1, oz1 = outer_pts[i + 1]
            ix0, iz0 = inner_pts[i]
            ix1, iz1 = inner_pts[i + 1]
            # y0 cap (normal -Y)
            self.quad((ox0, y0, oz0), (ox1, y0, oz1), (ix1, y0, iz1), (ix0, y0, iz0), mat)
            # y1 cap (normal +Y)
            self.quad((ox0, y1, oz0), (ix0, y1, iz0), (ix1, y1, iz1), (ox1, y1, oz1), mat)

    def finish(self, name: str) -> int:
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.verts, [], self.faces)
        for mat in self.materials:
            mesh.materials.append(mat)
        for face, slot in zip(mesh.polygons, self.slots):
            face.material_index = slot
            face.use_smooth = face.index in self.smooth_faces
        if any(uv is not None for uv in self.face_uvs):
            uv_layer = mesh.uv_layers.new(name="UVMap")
            for face, fuv in zip(mesh.polygons, self.face_uvs):
                if fuv is None:
                    for loop_idx in face.loop_indices:
                        uv_layer.data[loop_idx].uv = (0.0, 0.0)
                else:
                    for loop_idx, uv in zip(face.loop_indices, fuv):
                        uv_layer.data[loop_idx].uv = uv
        if mesh.validate(verbose=True):
            raise ValueError(f"{name}: invalid authored mesh")
        mesh.update()
        mesh.calc_loop_triangles()
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.collection.objects.link(obj)
        return len(mesh.loop_triangles)


def export_model(out_path: Path, build_fn) -> tuple[int, int, int]:
    """Reset Blender scene, run build_fn(MeshBuilder), export GLB, return (tris, mats, bytes)."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    builder = MeshBuilder()
    build_fn(builder)
    tris = builder.finish("Model")
    n_mats = len(builder.materials)
    bpy.ops.export_scene.gltf(
        filepath=str(out_path),
        export_format="GLB",
        export_texcoords=True,
        export_animations=False,
        export_cameras=False,
        export_lights=False,
    )
    size_bytes = out_path.stat().st_size
    print(f"  {out_path.name:28s}: {tris:5d} tris, {n_mats} mats, {size_bytes:7d} bytes")
    return tris, n_mats, size_bytes
