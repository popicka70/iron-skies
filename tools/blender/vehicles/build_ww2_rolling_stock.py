"""Build 5 original ADR-0015 procedural WW2 rolling-stock GLBs for Iron Skies.

Replaces the 4 excluded Sketchfab train downloads with clean, copyright-safe,
flight-sim-detailed colour-only PBR rolling stock (ZERO embedded images/textures):
  1. boxcar-g10.glb       (9.3 m,  1.5k-3.0k tris)  DRB G10 covered wooden freight wagon
  2. tankcar-zas.glb      (10.6 m, 2.0k-3.5k tris)  Welded 30,000 L fuel tank car
  3. tender-br52.glb      (9.2 m,  1.8k-3.0k tris)  Wannentender 2'2'T30 coal/water tender
  4. armored-gun-car.glb  (12.8 m, 2.0k-3.5k tris)  Sloped-armour BP-42 railway gun car
  5. flak-flatcar.glb     (12.2 m, 2.0k-3.5k tris)  Sandbagged Flakvierling 20 mm flatcar

Coordinate convention (matching TrainRenderer.cs and adapt_ccby_trains.py):
  - Blender: +X forward, +Z up, -Y right, wheel tread bottom at Z = 0.0,
             centred at X = 0 (mid-car) and Y = 0 (1.435 m track centreline).
  - glTF Y-up export: +X forward, +Y up, +Z right, railhead at Y = 0.0.

Usage:
  flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
      --python tools/blender/vehicles/build_ww2_rolling_stock.py -- \\
      --only all --render-dir /tmp/train-sanity
"""

from __future__ import annotations

import argparse
import json
import math
import random
import struct
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = ROOT / "game" / "assets" / "vehicles" / "trains"
HALF_GAUGE = 0.7175  # 1.435 m standard European gauge / 2
BUFFER_Y = 0.875     # Standard UIC buffer centre offset
BUFFER_Z = 1.05      # Standard UIC buffer centre height

# Original ADR-0015 colour-only Principled BSDF materials (linear RGB, Roughness, Metallic).
PALETTE: dict[str, tuple[tuple[float, float, float], float, float]] = {
    "ChassisBlack":   ((0.032, 0.034, 0.038), 0.72, 0.42),
    "IronDark":       ((0.055, 0.058, 0.064), 0.56, 0.68),
    "SteelTyre":      ((0.26, 0.27, 0.29),    0.34, 0.88),
    "Gunmetal":       ((0.075, 0.080, 0.090), 0.40, 0.84),
    "Brass":          ((0.52, 0.36, 0.14),    0.34, 0.86),
    "Anthracite":     ((0.045, 0.048, 0.054), 0.58, 0.36),
    "RedOxideChassis":((0.18, 0.025, 0.020),  0.60, 0.26),  # #6E1F1A sRGB approx linear
    "CoalBlack":      ((0.014, 0.015, 0.017), 0.94, 0.04),
    "BoxcarBrown":    ((0.145, 0.048, 0.032), 0.84, 0.04),  # DRB Rotbraun wood planks
    "BoxcarBrownAlt": ((0.118, 0.039, 0.026), 0.86, 0.04),  # Subtle plank variation
    "RoofSlate":      ((0.068, 0.073, 0.080), 0.84, 0.12),
    "TankSoot":       ((0.095, 0.102, 0.112), 0.54, 0.56),
    "TankBand":       ((0.145, 0.152, 0.162), 0.50, 0.64),
    "PanzerGrey":     ((0.110, 0.120, 0.132), 0.66, 0.30),
    "PanzerDark":     ((0.065, 0.072, 0.080), 0.70, 0.34),
    "SlitBlack":      ((0.009, 0.010, 0.012), 0.92, 0.05),
    "DeckTimber":     ((0.165, 0.115, 0.070), 0.88, 0.03),
    "DeckTimberAlt":  ((0.132, 0.092, 0.056), 0.90, 0.03),
    "Feldgrau":       ((0.115, 0.132, 0.095), 0.76, 0.22),
    "FeldgrauDark":   ((0.075, 0.088, 0.062), 0.78, 0.28),
    "Sandbag":        ((0.265, 0.220, 0.142), 0.95, 0.01),
    "AmmoCrate":      ((0.175, 0.148, 0.088), 0.86, 0.05),
    "LampGlass":      ((0.42, 0.38, 0.28),    0.20, 0.15),
}

BUDGETS: dict[str, tuple[float, int, int, int]] = {
    # slug: (target_length_m, min_tris, max_tris, max_bytes)
    "boxcar-g10":      (9.3,  1500, 3000, 350_000),
    "tankcar-zas":     (10.6, 2000, 3500, 400_000),
    "tender-br52":     (9.2,  1800, 3000, 350_000),
    "armored-gun-car": (12.8, 2000, 3500, 400_000),
    "flak-flatcar":    (12.2, 2000, 3500, 400_000),
}


class MeshBuilder:
    """Lightweight multi-material bmesh builder outputting one object per material."""

    def __init__(self) -> None:
        self._bms: dict[str, bmesh.types.BMesh] = {}

    def _bm(self, mat: str) -> bmesh.types.BMesh:
        bm = self._bms.get(mat)
        if bm is None:
            bm = bmesh.new()
            self._bms[mat] = bm
        return bm

    def box(self, mat: str, center: tuple[float, float, float],
            size: tuple[float, float, float],
            rot_euler: tuple[float, float, float] = (0.0, 0.0, 0.0),
            bevel: float = 0.0) -> None:
        bm = self._bm(mat)
        mat4 = Matrix.Translation(center)
        if any(rot_euler):
            mat4 = mat4 @ Matrix.Rotation(rot_euler[2], 4, "Z") @ Matrix.Rotation(rot_euler[1], 4, "Y") @ Matrix.Rotation(rot_euler[0], 4, "X")
        mat4 = mat4 @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
        res = bmesh.ops.create_cube(bm, size=1.0, matrix=mat4)
        if bevel > 0.0:
            verts = res["verts"]
            edges = list({e for v in verts for e in v.link_edges})
            bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=1, affect="EDGES", clamp_overlap=True)

    def prism_yz(self, mat: str, x0: float, x1: float, yz_pts: list[tuple[float, float]]) -> None:
        """Extrude a closed 2D (y, z) polygon along X from x0 to x1."""
        bm = self._bm(mat)
        r0 = [bm.verts.new((x0, y, z)) for y, z in yz_pts]
        r1 = [bm.verts.new((x1, y, z)) for y, z in yz_pts]
        bm.faces.new(list(reversed(r0)))
        bm.faces.new(r1)
        n = len(yz_pts)
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new([r0[i], r0[j], r1[j], r1[i]])

    def prism_xz(self, mat: str, y0: float, y1: float, xz_pts: list[tuple[float, float]]) -> None:
        """Extrude a closed 2D (x, z) polygon along Y from y0 to y1."""
        bm = self._bm(mat)
        r0 = [bm.verts.new((x, y0, z)) for x, z in xz_pts]
        r1 = [bm.verts.new((x, y1, z)) for x, z in xz_pts]
        bm.faces.new(r0)
        bm.faces.new(list(reversed(r1)))
        n = len(xz_pts)
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new([r0[i], r1[i], r1[j], r0[j]])

    def cyl_axis(self, mat: str, p0: tuple[float, float, float], p1: tuple[float, float, float],
                 r0: float, r1: float | None = None, segs: int = 12, cap: bool = True) -> None:
        """Create a cylinder or frustum between 3D points p0 and p1."""
        if r1 is None:
            r1 = r0
        v0, v1 = Vector(p0), Vector(p1)
        axis = v1 - v0
        length = axis.length
        if length < 1e-6:
            return
        quat = axis.normalized().to_track_quat("Z", "X")
        mat4 = Matrix.Translation((v0 + v1) * 0.5) @ quat.to_matrix().to_4x4()
        bm = self._bm(mat)
        bmesh.ops.create_cone(
            bm, cap_ends=cap, cap_tris=False, segments=segs,
            radius1=r0, radius2=r1, depth=length, matrix=mat4,
        )

    def revolved_x(self, mat: str, x_center: float, y_center: float, z_center: float,
                   profile: list[tuple[float, float]], segs: int = 18) -> None:
        """Revolve (dx, radius) profile around X axis."""
        bm = self._bm(mat)
        rings: list[list[bmesh.types.BMVert]] = []
        for dx, r in profile:
            if r <= 1e-5:
                v = bm.verts.new((x_center + dx, y_center, z_center))
                rings.append([v])
            else:
                ring = []
                for s in range(segs):
                    ang = 2.0 * math.pi * s / segs
                    ring.append(bm.verts.new((x_center + dx, y_center + math.cos(ang) * r, z_center + math.sin(ang) * r)))
                rings.append(ring)
        for a, b in zip(rings, rings[1:]):
            if len(a) == 1 and len(b) > 1:
                for s in range(segs):
                    bm.faces.new([a[0], b[(s + 1) % segs], b[s]])
            elif len(a) > 1 and len(b) == 1:
                for s in range(segs):
                    bm.faces.new([a[s], a[(s + 1) % segs], b[0]])
            elif len(a) > 1 and len(b) > 1:
                for s in range(segs):
                    sn = (s + 1) % segs
                    bm.faces.new([a[s], a[sn], b[sn], b[s]])

    def ellipsoid(self, mat: str, center: tuple[float, float, float],
                  radii: tuple[float, float, float], u_segs: int = 8, v_segs: int = 5) -> None:
        bm = self._bm(mat)
        mat4 = Matrix.Translation(center) @ Matrix.Diagonal((radii[0], radii[1], radii[2], 1.0))
        bmesh.ops.create_uvsphere(bm, u_segments=u_segs, v_segments=v_segs, radius=1.0, matrix=mat4)

    def finalize(self, smooth_mats: set[str] | None = None) -> list[bpy.types.Object]:
        smooth_mats = smooth_mats or set()
        mats = {}
        for name in self._bms:
            rgb, rough, metal = PALETTE[name]
            mat = bpy.data.materials.new(name=name)
            mat.use_nodes = True
            nt = mat.node_tree
            nt.nodes.clear()
            out = nt.nodes.new("ShaderNodeOutputMaterial")
            bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
            bsdf.inputs["Base Color"].default_value = (rgb[0], rgb[1], rgb[2], 1.0)
            bsdf.inputs["Roughness"].default_value = rough
            bsdf.inputs["Metallic"].default_value = metal
            nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
            mats[name] = mat

        objs: list[bpy.types.Object] = []
        for name, bm in self._bms.items():
            bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
            mesh = bpy.data.meshes.new(name)
            bm.to_mesh(mesh)
            bm.free()
            mesh.materials.append(mats[name])
            smooth = name in smooth_mats
            for p in mesh.polygons:
                p.use_smooth = smooth
            mesh.update()
            obj = bpy.data.objects.new(name, mesh)
            bpy.context.scene.collection.objects.link(obj)
            objs.append(obj)
        return objs


def add_wheelset(mb: MeshBuilder, x: float, radius: float = 0.46,
                 center_mat: str = "IronDark", spoked: bool = False, segs: int = 12) -> None:
    """Standard 1.435 m gauge wheelset with tread bottom strictly at Z = 0.0."""
    zc = radius
    mb.cyl_axis("IronDark", (x, -0.92, zc), (x, 0.92, zc), 0.075, segs=6)
    for side in (-1.0, 1.0):
        yt = side * HALF_GAUGE
        # Outer bright steel tyre ring (tread bottom strictly at Z = 0.0).
        mb.cyl_axis("SteelTyre", (x, yt - side * 0.068, zc), (x, yt + side * 0.068, zc), radius, segs=segs)
        # Inner wheel flange (slightly recessed vertically so railhead min Z remains 0.0).
        yf = yt - side * 0.068
        mb.cyl_axis("SteelTyre", (x, yf - side * 0.020, zc + 0.012), (x, yf + side * 0.004, zc + 0.012), radius - 0.012, segs=segs, cap=False)
        if spoked:
            mb.cyl_axis(center_mat, (x, yt - side * 0.032, zc), (x, yt + side * 0.032, zc), radius * 0.72, segs=segs)
            mb.cyl_axis(center_mat, (x, yt - side * 0.056, zc), (x, yt + side * 0.072, zc), radius * 0.24, segs=6)
            for s in range(6):
                ang = s * math.pi / 3.0
                dx, dz = math.cos(ang) * radius * 0.80, math.sin(ang) * radius * 0.80
                mb.cyl_axis(center_mat, (x, yt + side * 0.065, zc), (x + dx, yt + side * 0.065, zc + dz), 0.024, segs=4, cap=False)
        else:
            mb.cyl_axis(center_mat, (x, yt - side * 0.052, zc), (x, yt + side * 0.070, zc), radius * 0.80, segs=segs)


def add_bogie(mb: MeshBuilder, cx: float, half_wb: float = 0.88, radius: float = 0.44,
              center_mat: str = "IronDark", frame_mat: str = "ChassisBlack", segs: int = 12) -> None:
    """European 2-axle diamond/press-steel freight bogie."""
    add_wheelset(mb, cx - half_wb, radius=radius, center_mat=center_mat, segs=segs)
    add_wheelset(mb, cx + half_wb, radius=radius, center_mat=center_mat, segs=segs)
    zc = radius
    # Cross bolster
    mb.box(frame_mat, (cx, 0.0, zc + 0.30), (0.44, 1.92, 0.22))
    for side in (-1.0, 1.0):
        yf = side * 0.96
        # Top arch bar & lower tie bar
        mb.box(frame_mat, (cx, yf, zc + 0.25), (half_wb * 2.0 + 0.65, 0.10, 0.13))
        mb.box(frame_mat, (cx, yf, zc - 0.08), (half_wb * 2.0 + 0.46, 0.09, 0.09))
        # Diagonal gussets
        mb.box(frame_mat, (cx - half_wb * 0.48, yf, zc + 0.09), (0.72, 0.08, 0.09), rot_euler=(0.0, 0.42, 0.0))
        mb.box(frame_mat, (cx + half_wb * 0.48, yf, zc + 0.09), (0.72, 0.08, 0.09), rot_euler=(0.0, -0.42, 0.0))
        # Spring nest
        mb.box(frame_mat, (cx, yf, zc + 0.10), (0.34, 0.14, 0.24))
        # Journal / axleboxes
        for ax in (cx - half_wb, cx + half_wb):
            mb.box(frame_mat, (ax, yf, zc + 0.03), (0.26, 0.17, 0.28))


def add_buffers_and_couplers(mb: MeshBuilder, half_len: float, headstock_x: float,
                             frame_mat: str = "ChassisBlack") -> None:
    """Twin UIC side buffers terminating exactly at +/-half_len, plus central screw hook."""
    for sign in (-1.0, 1.0):
        hx = sign * headstock_x
        bx = sign * half_len
        # Buffer beam / headstock
        mb.box(frame_mat, (hx - sign * 0.09, 0.0, BUFFER_Z - 0.02), (0.18, 2.52, 0.30))
        for side in (-1.0, 1.0):
            by = side * BUFFER_Y
            # Buffer housing sleeve
            mb.cyl_axis(frame_mat, (hx, by, BUFFER_Z), (hx + sign * 0.36, by, BUFFER_Z), 0.115, 0.095, segs=6, cap=False)
            # Plunger shank
            mb.cyl_axis("IronDark", (hx + sign * 0.32, by, BUFFER_Z), (bx - sign * 0.05, by, BUFFER_Z), 0.068, 0.068, segs=6, cap=False)
            # Buffer face plate (exact outer edge at +/- half_len)
            mb.cyl_axis("SteelTyre", (bx - sign * 0.05, by, BUFFER_Z), (bx, by, BUFFER_Z), 0.20, 0.19, segs=8)
        # Screw coupler hook & hanging link
        mb.box("IronDark", (hx + sign * 0.18, 0.0, BUFFER_Z - 0.04), (0.36, 0.07, 0.11))
        mb.box("IronDark", (hx + sign * 0.34, 0.0, BUFFER_Z - 0.13), (0.10, 0.11, 0.20))


def add_underframe(mb: MeshBuilder, frame_half_len: float, width: float = 2.46,
                   z_top: float = 1.24, frame_mat: str = "ChassisBlack") -> None:
    """Twin solebars, crossbearers, brake cylinder & auxiliary reservoir."""
    for side in (-1.0, 1.0):
        mb.box(frame_mat, (0.0, side * (width * 0.5 - 0.08), z_top - 0.13), (frame_half_len * 2.0, 0.12, 0.26))
        mb.box(frame_mat, (0.0, side * (width * 0.5 - 0.08), z_top - 0.25), (frame_half_len * 2.0, 0.18, 0.05))
    # Centre spine sill
    mb.box(frame_mat, (0.0, 0.0, z_top - 0.12), (frame_half_len * 2.0 - 0.2, 0.34, 0.22))
    # Crossmembers
    n_cross = max(3, int(frame_half_len * 0.9))
    for i in range(n_cross):
        cx = -frame_half_len + 0.8 + (2.0 * (frame_half_len - 0.8)) * (i / max(1, n_cross - 1))
        mb.box(frame_mat, (cx, 0.0, z_top - 0.12), (0.12, width - 0.16, 0.20))
    # Air brake cylinder & reservoir underneath
    mb.cyl_axis("IronDark", (-0.85, -0.35, z_top - 0.36), (0.35, -0.35, z_top - 0.36), 0.19, segs=8)
    mb.cyl_axis("IronDark", (0.25, 0.38, z_top - 0.34), (1.15, 0.38, z_top - 0.34), 0.16, segs=8)


def build_boxcar_g10() -> set[str]:
    """DRB G10 European wooden-plank covered goods wagon (9.3 m over buffers)."""
    mb = MeshBuilder()
    half_len = 4.65
    headstock_x = 4.08
    body_hl = 4.02
    body_hw = 1.375
    z_floor = 1.24
    z_eave = 3.36
    z_ridge = 3.88

    # Underframe + 2 spoked axles + W-iron axleboxes + leaf springs
    add_underframe(mb, headstock_x, width=2.48, z_top=z_floor)
    add_buffers_and_couplers(mb, half_len, headstock_x)
    for ax in (-2.25, 2.25):
        add_wheelset(mb, ax, radius=0.47, center_mat="IronDark", spoked=True, segs=12)
        for side in (-1.0, 1.0):
            yw = side * 0.96
            mb.box("ChassisBlack", (ax, yw, 0.49), (0.26, 0.18, 0.30))
            mb.box("ChassisBlack", (ax, yw, 0.72), (0.98, 0.10, 0.10))
            mb.box("ChassisBlack", (ax - 0.26, yw, 0.68), (0.08, 0.12, 0.46))
            mb.box("ChassisBlack", (ax + 0.26, yw, 0.68), (0.08, 0.12, 0.46))
            # Brake shoes snug against the wheel tyre rim + vertical hangers up to solebar
            mb.box("IronDark", (ax - 0.48, side * HALF_GAUGE, 0.47), (0.08, 0.09, 0.22))
            mb.box("IronDark", (ax + 0.48, side * HALF_GAUGE, 0.47), (0.08, 0.09, 0.22))
            mb.box("IronDark", (ax - 0.48, side * HALF_GAUGE, 0.74), (0.04, 0.04, 0.38))
            mb.box("IronDark", (ax + 0.48, side * HALF_GAUGE, 0.74), (0.04, 0.04, 0.38))
    # Longitudinal brake tie rods & deck floor edge
    mb.box("ChassisBlack", (0.0, 0.0, z_floor + 0.03), (body_hl * 2.0, body_hw * 2.0, 0.07))

    # Main wooden-plank wagon body (horizontal alternating plank relief tone, zero gaps!)
    n_bands = 4
    band_h = (z_eave - z_floor - 0.06) / n_bands
    for bi in range(n_bands):
        mat = "BoxcarBrown" if bi % 2 == 0 else "BoxcarBrownAlt"
        bz = z_floor + 0.06 + (bi + 0.5) * band_h
        y_step = 0.008 if bi % 2 == 0 else 0.0
        mb.box(mat, (0.0, 0.0, bz), (body_hl * 2.0, body_hw * 2.0 + y_step, band_h * 1.02))

    # Corner posts & steel vertical/diagonal bracing straps on both sides
    for side in (-1.0, 1.0):
        ys = side * (body_hw + 0.025)
        for px in (-3.96, -2.55, -1.02, 1.02, 2.55, 3.96):
            mb.box("IronDark", (px, ys, (z_floor + z_eave) * 0.5), (0.09, 0.05, z_eave - z_floor))
        # Diagonal X/V bracing bays
        for dx, ang in ((-3.25, 0.56), (-1.78, -0.56), (1.78, 0.56), (3.25, -0.56)):
            mb.box("IronDark", (dx, ys, (z_floor + z_eave) * 0.5), (0.08, 0.045, 2.32), rot_euler=(0.0, ang, 0.0))
        # Sliding centre cargo door + upper/lower runner rails + handle
        mb.box("BoxcarBrownAlt", (0.0, side * (body_hw + 0.045), z_floor + 1.06), (1.92, 0.08, 1.98))
        mb.box("IronDark", (0.0, side * (body_hw + 0.08), z_floor + 2.06), (3.85, 0.06, 0.07))
        mb.box("IronDark", (0.0, side * (body_hw + 0.08), z_floor + 0.05), (3.85, 0.07, 0.08))
        for dx in (-0.94, 0.0, 0.94):
            mb.box("IronDark", (dx, side * (body_hw + 0.085), z_floor + 1.06), (0.07, 0.04, 1.98))
        # Side ventilation louvre hatches
        for vx in (-3.25, 3.25):
            mb.box("IronDark", (vx, side * (body_hw + 0.035), z_eave - 0.34), (0.64, 0.04, 0.36))
        # Corner footboard step under sliding door
        mb.box("ChassisBlack", (0.0, side * (body_hw + 0.08), 0.72), (1.40, 0.24, 0.05))
        for sx in (-0.60, 0.60):
            mb.box("ChassisBlack", (sx, side * (body_hw + 0.02), 0.98), (0.05, 0.05, 0.52))
    # End steel bracing & end grab bars
    for end in (-1.0, 1.0):
        xe = end * (body_hl + 0.025)
        for py in (-1.30, -0.45, 0.45, 1.30):
            mb.box("IronDark", (xe, py, (z_floor + z_eave) * 0.5), (0.05, 0.08, z_eave - z_floor))
        mb.box("IronDark", (xe, 0.0, z_eave - 0.40), (0.05, 2.66, 0.08))
        mb.box("IronDark", (xe, 0.0, z_floor + 0.45), (0.05, 2.66, 0.08))

    # Arched overhanging tarred roof with subtle ridge ribs
    roof_pts = []
    n_arc = 8
    rw = body_hw + 0.14
    for i in range(n_arc + 1):
        t = -1.0 + 2.0 * i / n_arc
        y = t * rw
        z = z_eave + (z_ridge - z_eave) * (1.0 - t * t)
        roof_pts.append((y, z))
    for i in range(n_arc, -1, -1):
        t = -1.0 + 2.0 * i / n_arc
        y = t * rw
        z = z_eave - 0.09 + (z_ridge - z_eave) * (1.0 - t * t)
        roof_pts.append((y, z))
    mb.prism_yz("RoofSlate", -(body_hl + 0.18), body_hl + 0.18, roof_pts)
    # Transverse roof rib strips
    for rx in (-3.6, -2.4, -1.2, 0.0, 1.2, 2.4, 3.6):
        rib_pts = [(y, z + 0.03) for y, z in roof_pts[: n_arc + 1]] + list(reversed(roof_pts[: n_arc + 1]))
        mb.prism_yz("IronDark", rx - 0.03, rx + 0.03, rib_pts)

    mb.finalize(smooth_mats={"SteelTyre"})
    return {"SteelTyre"}


def build_tankcar_zas() -> set[str]:
    """30,000 L cylindrical welded fuel tank car (10.6 m over buffers)."""
    mb = MeshBuilder()
    half_len = 5.30
    headstock_x = 4.72
    z_deck = 1.22
    add_underframe(mb, headstock_x, width=2.46, z_top=z_deck)
    add_buffers_and_couplers(mb, half_len, headstock_x)
    add_bogie(mb, -3.10, half_wb=0.88, radius=0.44, segs=10)
    add_bogie(mb, 3.10, half_wb=0.88, radius=0.44, segs=10)

    # End braking platform grates & handrails
    for end in (-1.0, 1.0):
        mb.box("IronDark", (end * 4.46, 0.0, z_deck + 0.03), (0.58, 2.44, 0.06))
        for side in (-1.0, 1.0):
            mb.cyl_axis("IronDark", (end * 4.65, side * 1.15, z_deck), (end * 4.65, side * 1.15, z_deck + 0.96), 0.025, segs=4, cap=False)
        mb.cyl_axis("IronDark", (end * 4.65, -1.15, z_deck + 0.96), (end * 4.65, 1.15, z_deck + 0.96), 0.025, segs=4, cap=False)

    # Main cylindrical tank with dished ellipsoidal heads
    tank_z = 2.44
    tank_r = 1.14
    profile = [
        (-4.35, 0.0), (-4.28, 0.45), (-4.14, 0.80), (-3.96, 1.04), (-3.76, tank_r),
        (3.76, tank_r), (3.96, 1.04), (4.14, 0.80), (4.28, 0.45), (4.35, 0.0),
    ]
    mb.revolved_x("TankSoot", 0.0, 0.0, tank_z, profile, segs=18)

    # Circumferential tank weld/reinforcing bands & saddle cradles
    for bx in (-3.25, -1.95, 0.0, 1.95, 3.25):
        mb.cyl_axis("TankBand", (bx - 0.07, 0.0, tank_z), (bx + 0.07, 0.0, tank_z), tank_r + 0.022, segs=18, cap=False)
    for sx in (-3.10, -1.95, 1.95, 3.10):
        mb.box("ChassisBlack", (sx, 0.0, z_deck + 0.34), (0.34, 2.26, 0.68))
        mb.box("IronDark", (sx, 0.0, z_deck + 0.08), (0.50, 2.42, 0.14))

    # Top expansion dome, manway lid, relief valves
    mb.cyl_axis("TankSoot", (0.0, 0.0, tank_z + 0.92), (0.0, 0.0, tank_z + 1.40), 0.48, 0.46, segs=12)
    mb.cyl_axis("TankBand", (0.0, 0.0, tank_z + 1.40), (0.0, 0.0, tank_z + 1.46), 0.50, 0.48, segs=12)
    mb.cyl_axis("IronDark", (0.0, 0.0, tank_z + 1.46), (0.0, 0.0, tank_z + 1.54), 0.28, 0.26, segs=10)
    mb.cyl_axis("Brass", (0.28, 0.0, tank_z + 1.46), (0.28, 0.0, tank_z + 1.62), 0.045, 0.038, segs=6)

    # Top catwalk grating & safety handrails around dome (supported by tank brackets)
    for side in (-1.0, 1.0):
        yc = side * 0.64
        mb.box("IronDark", (0.0, yc, tank_z + 1.08), (4.60, 0.38, 0.05))
        for px in (-2.15, -1.0, 0.0, 1.0, 2.15):
            mb.cyl_axis("IronDark", (px, yc - side * 0.10, tank_z + 0.76), (px, yc + side * 0.08, tank_z + 1.08), 0.024, segs=4, cap=False)
            mb.cyl_axis("IronDark", (px, yc + side * 0.17, tank_z + 1.08), (px, yc + side * 0.17, tank_z + 1.48), 0.018, segs=4, cap=False)
        mb.cyl_axis("IronDark", (-2.15, yc + side * 0.17, tank_z + 1.48), (2.15, yc + side * 0.17, tank_z + 1.48), 0.02, segs=4, cap=False)
        mb.cyl_axis("IronDark", (-2.15, yc + side * 0.17, tank_z + 1.28), (2.15, yc + side * 0.17, tank_z + 1.28), 0.016, segs=4, cap=False)
    # Side access ladder (both sides) curving snugly up tank shoulder to catwalk
    for side in (-1.0, 1.0):
        yl_bot = side * (tank_r + 0.10)
        yl_top = side * 0.82
        for lx in (-0.24, 0.24):
            mb.cyl_axis("IronDark", (lx, yl_bot, z_deck), (lx, yl_top, tank_z + 1.08), 0.022, segs=4, cap=False)
        for ri in range(6):
            t = ri / 5.0
            ry = yl_bot + t * (yl_top - yl_bot)
            rz = z_deck + 0.16 + t * (tank_z + 0.92 - z_deck)
            mb.cyl_axis("IronDark", (-0.24, ry, rz), (0.24, ry, rz), 0.016, segs=4, cap=False)
    # Bottom discharge pipe manifold
    mb.cyl_axis("IronDark", (0.0, 0.0, z_deck - 0.18), (0.0, 0.0, tank_z - tank_r + 0.05), 0.14, segs=10)
    mb.cyl_axis("IronDark", (0.0, -0.75, z_deck - 0.18), (0.0, 0.75, z_deck - 0.18), 0.075, segs=8)

    mb.finalize(smooth_mats={"TankSoot", "TankBand", "SteelTyre"})
    return {"TankSoot", "TankBand", "SteelTyre"}


def build_tender_br52() -> set[str]:
    """DRB Wannentender 2'2'T30 Kriegslok bathtub tender (9.2 m over buffers)."""
    mb = MeshBuilder()
    half_len = 4.60
    headstock_x = 4.02
    z_frame = 1.24
    # Red-oxide chassis & wheel centers matching loco-br01.glb!
    add_underframe(mb, headstock_x, width=2.48, z_top=z_frame, frame_mat="RedOxideChassis")
    add_buffers_and_couplers(mb, half_len, headstock_x, frame_mat="RedOxideChassis")
    add_bogie(mb, -2.55, half_wb=0.86, radius=0.45, center_mat="RedOxideChassis", frame_mat="RedOxideChassis", segs=10)
    add_bogie(mb, 2.55, half_wb=0.86, radius=0.45, center_mat="RedOxideChassis", frame_mat="RedOxideChassis", segs=10)

    # Distinctive Wannentender curved bathtub body cross-section (in Y-Z plane)
    hull_pts = [
        (-0.85, z_frame - 0.04),
        (-1.26, z_frame + 0.16),
        (-1.42, z_frame + 0.56),
        (-1.45, 3.04),
        (-1.40, 3.16),
        (1.40, 3.16),
        (1.45, 3.04),
        (1.42, z_frame + 0.56),
        (1.26, z_frame + 0.16),
        (0.85, z_frame - 0.04),
    ]
    mb.prism_yz("Anthracite", -3.96, 3.96, hull_pts)

    # Exterior welded rib stiffeners flush along the vertical upper side walls
    for rx in (-3.2, -2.1, -1.0, 0.1, 1.2, 2.3, 3.4):
        for side in (-1.0, 1.0):
            mb.box("IronDark", (rx, side * 1.45, 2.43), (0.06, 0.04, 1.22))

    # Raised flared coal bunker coaming (toward +X front half facing loco cab)
    for side in (-1.0, 1.0):
        mb.box("Anthracite", (0.72, side * 1.38, 3.42), (5.32, 0.08, 0.58), rot_euler=(-side * 0.14, 0.0, 0.0))
        mb.box("IronDark", (0.72, side * 1.43, 3.70), (5.36, 0.09, 0.06))
    # Front bunker bulkhead & cab transition apron (+X faces locomotive!)
    mb.box("Anthracite", (3.36, 0.0, 3.42), (0.10, 2.74, 0.58))
    mb.box("IronDark", (3.72, 0.0, 3.12), (0.64, 2.66, 0.08))
    mb.box("IronDark", (3.98, 0.0, 2.38), (0.08, 1.20, 1.42))
    # Sloped rear bunker bulkhead
    mb.box("Anthracite", (-1.94, 0.0, 3.38), (0.10, 2.70, 0.52), rot_euler=(0.0, 0.28, 0.0))

    # Sculpted irregular coal heap piled inside bunker
    rng = random.Random(1942)
    nx, ny = 8, 6
    bm = mb._bm("CoalBlack")
    grid = []
    for ix in range(nx + 1):
        row = []
        tx = ix / nx
        x = -1.86 + tx * 5.14
        for iy in range(ny + 1):
            ty = iy / ny
            y = -1.26 + ty * 2.52
            ex = math.sin(tx * math.pi)
            ey = math.sin(ty * math.pi)
            z = 3.22 + 0.66 * (ex ** 0.7) * (ey ** 0.6)
            if 0 < ix < nx and 0 < iy < ny:
                z += rng.uniform(-0.08, 0.09)
            row.append(bm.verts.new((x, y, z)))
        grid.append(row)
    for ix in range(nx):
        for iy in range(ny):
            bm.faces.new([grid[ix][iy], grid[ix + 1][iy], grid[ix + 1][iy + 1], grid[ix][iy + 1]])
    # Coal lumps seated deeper inside heap crest for organic silhouette
    for _ in range(10):
        lx = rng.uniform(-1.3, 2.9)
        ly = rng.uniform(-0.95, 0.95)
        lz = 3.46 + rng.uniform(0.0, 0.22)
        mb.ellipsoid("CoalBlack", (lx, ly, lz), (rng.uniform(0.18, 0.30), rng.uniform(0.16, 0.26), rng.uniform(0.10, 0.16)), u_segs=5, v_segs=3)

    # Rear water-filling hatches, vertical ladder, rear grab rails & blackout lamps
    for hy in (-0.72, 0.72):
        mb.box("IronDark", (-3.05, hy, 3.23), (0.98, 0.64, 0.16))
        mb.cyl_axis("IronDark", (-3.05, hy, 3.31), (-3.05, hy, 3.38), 0.18, segs=6)
    for ly in (-0.22, 0.22):
        mb.cyl_axis("IronDark", (-4.05, ly, 1.32), (-4.05, ly, 3.22), 0.024, segs=4, cap=False)
    for rz in (1.50, 1.84, 2.18, 2.52, 2.86):
        mb.cyl_axis("IronDark", (-4.05, -0.22, rz), (-4.05, 0.22, rz), 0.018, segs=4, cap=False)
    for side in (-1.0, 1.0):
        mb.cyl_axis("IronDark", (-4.04, side * 0.92, 1.48), (-4.04, side * 0.92, 1.72), 0.13, segs=6)
        mb.cyl_axis("LampGlass", (-4.12, side * 0.92, 1.60), (-4.07, side * 0.92, 1.60), 0.075, segs=6)
        # Front cab-end vertical grab rails
        mb.cyl_axis("IronDark", (4.00, side * 1.40, 1.50), (4.00, side * 1.40, 3.05), 0.024, segs=4, cap=False)

    mb.finalize(smooth_mats={"SteelTyre"})
    return {"SteelTyre"}


def build_armored_gun_car() -> set[str]:
    """Sloped-armour BP-42-style WW2 railway gun car (12.8 m over buffers)."""
    mb = MeshBuilder()
    half_len = 6.40
    headstock_x = 5.80
    add_underframe(mb, headstock_x, width=2.52, z_top=1.22, frame_mat="PanzerDark")
    add_buffers_and_couplers(mb, half_len, headstock_x, frame_mat="PanzerDark")
    add_bogie(mb, -3.70, half_wb=0.92, radius=0.44, center_mat="PanzerDark", frame_mat="PanzerDark", segs=12)
    add_bogie(mb, 3.70, half_wb=0.92, radius=0.44, center_mat="PanzerDark", frame_mat="PanzerDark", segs=12)

    # Sloped armoured lower side skirts protecting bogies
    body_hl = 5.58
    skirt_yz = [
        (-1.50, 0.72), (-1.53, 1.32), (1.53, 1.32), (1.50, 0.72),
        (1.38, 0.72), (1.38, 1.24), (-1.38, 1.24), (-1.38, 0.72),
    ]
    mb.prism_yz("PanzerDark", -body_hl, body_hl, skirt_yz)

    # Main sloped armoured casemate hull (bevelled upper tumblehome)
    casemate_yz = [
        (-1.52, 1.32), (-1.52, 2.15), (-1.22, 2.94), (1.22, 2.94), (1.52, 2.15), (1.52, 1.32),
    ]
    mb.prism_yz("PanzerGrey", -body_hl, body_hl, casemate_yz)
    # Sloped armored prow/stern end glacis caps (sloping inward at top!)
    for end in (-1.0, 1.0):
        mb.box("PanzerGrey", (end * 5.60, 0.0, 1.98), (0.30, 2.90, 1.24), rot_euler=(0.0, -end * 0.22, 0.0))
        # Armored end gangway door
        mb.box("PanzerDark", (end * 5.72, 0.0, 1.94), (0.14, 0.96, 1.18), rot_euler=(0.0, -end * 0.12, 0.0))
        # Step stirrups at corners with vertical iron hangers connecting up to skirt
        for side in (-1.0, 1.0):
            mb.box("IronDark", (end * 5.38, side * 1.45, 0.54), (0.50, 0.14, 0.06))
            for hx in (end * 5.18, end * 5.58):
                mb.box("IronDark", (hx, side * 1.45, 0.66), (0.04, 0.05, 0.24))

    # Side vision slits, gun ports, brow visors & vertical seam plates
    for side in (-1.0, 1.0):
        for sx in (-4.2, -2.5, 2.5, 4.2):
            mb.box("SlitBlack", (sx, side * 1.42, 2.40), (0.68, 0.08, 0.14), rot_euler=(-side * 0.36, 0.0, 0.0))
            mb.box("PanzerDark", (sx, side * 1.45, 2.50), (0.76, 0.09, 0.05), rot_euler=(-side * 0.36, 0.0, 0.0))
            # Lower hull MG/pistol port
            mb.box("SlitBlack", (sx, side * 1.53, 1.82), (0.24, 0.06, 0.20))
        for rx in (-3.35, -1.65, 1.65, 3.35):
            mb.box("PanzerDark", (rx, side * 1.53, 1.72), (0.07, 0.04, 0.80))

    # Roof vents & armored hatch covers
    for vx in (-3.4, 3.4):
        mb.box("PanzerDark", (vx, 0.0, 2.98), (1.15, 0.92, 0.12))
    mb.box("PanzerDark", (-1.85, 0.55, 2.99), (0.56, 0.56, 0.14))
    mb.box("PanzerDark", (1.85, -0.55, 2.99), (0.56, 0.56, 0.14))

    # Armored turret barbette ring + sloped hexagonal turret + commander cupola
    mb.cyl_axis("PanzerDark", (0.2, 0.0, 2.90), (0.2, 0.0, 3.12), 1.18, 1.14, segs=12)
    turret_pts = [
        (-1.05, 3.10), (-0.82, 3.74), (0.82, 3.74), (1.05, 3.10),
    ]
    mb.prism_yz("PanzerGrey", -0.85, 1.25, turret_pts)
    # Tapered front turret glacis mantlet facing +X
    mb.box("PanzerDark", (1.36, 0.0, 3.44), (0.36, 1.18, 0.52), rot_euler=(0.0, 0.28, 0.0))
    # Turret rear stowage bustle
    mb.box("PanzerDark", (-1.12, 0.0, 3.42), (0.58, 1.24, 0.44))
    # Commander cupola
    mb.cyl_axis("PanzerDark", (-0.10, 0.0, 3.72), (-0.10, 0.0, 3.98), 0.38, 0.36, segs=10)
    mb.cyl_axis("PanzerGrey", (-0.10, 0.0, 3.98), (-0.10, 0.0, 4.04), 0.40, 0.34, segs=10)

    # Long 75 mm gun barrel + recoil collar + muzzle brake pointing forward (+X)
    elev = math.radians(6.0)
    p_base = Vector((1.42, 0.0, 3.44))
    dvec = Vector((math.cos(elev), 0.0, math.sin(elev)))
    mb.cyl_axis("Gunmetal", tuple(p_base), tuple(p_base + dvec * 0.90), 0.135, 0.11, segs=10)
    mb.cyl_axis("Gunmetal", tuple(p_base + dvec * 0.88), tuple(p_base + dvec * 3.15), 0.088, 0.068, segs=10)
    mb.cyl_axis("Gunmetal", tuple(p_base + dvec * 3.12), tuple(p_base + dvec * 3.46), 0.115, 0.115, segs=10)
    # Coaxial stub barrel next to main gun
    mb.cyl_axis("Gunmetal", tuple(p_base + Vector((0.0, 0.30, 0.0))), tuple(p_base + Vector((0.46, 0.30, 0.02))), 0.032, 0.028, segs=6)

    mb.finalize(smooth_mats={"Gunmetal", "SteelTyre"})
    return {"Gunmetal", "SteelTyre"}


def build_flak_flatcar() -> set[str]:
    """Heavy flatbed with sandbagged shielded Flakvierling 20 mm AA mount (12.2 m)."""
    mb = MeshBuilder()
    half_len = 6.10
    headstock_x = 5.52
    z_deck = 1.24
    add_underframe(mb, headstock_x, width=2.66, z_top=z_deck)
    add_buffers_and_couplers(mb, half_len, headstock_x)
    add_bogie(mb, -3.55, half_wb=0.88, radius=0.44, segs=10)
    add_bogie(mb, 3.55, half_wb=0.88, radius=0.44, segs=10)

    # Planked wooden flatbed deck with subtle alternating plank tones & steel rim
    n_planks = 9
    pw = 2.86 / n_planks
    for pi in range(n_planks):
        py = -1.43 + (pi + 0.5) * pw
        mat = "DeckTimber" if pi % 2 == 0 else "DeckTimberAlt"
        mb.box(mat, (0.0, py, z_deck + 0.045), (10.94, pw * 0.96, 0.09))
    for side in (-1.0, 1.0):
        mb.box("IronDark", (0.0, side * 1.46, z_deck + 0.04), (11.02, 0.06, 0.14))
        # Low folded drop-sideboards / stake pockets along outer deck
        mb.box("FeldgrauDark", (0.0, side * 1.44, z_deck + 0.30), (10.88, 0.06, 0.42))
        for px in (-5.0, -3.4, -1.8, 0.0, 1.8, 3.4, 5.0):
            mb.box("IronDark", (px, side * 1.48, z_deck + 0.28), (0.08, 0.06, 0.52))
    # End wooden bulkheads / splinters
    for end in (-1.0, 1.0):
        mb.box("FeldgrauDark", (end * 5.46, 0.0, z_deck + 0.30), (0.07, 2.94, 0.42))

    # Central raised octagon AA firing plinth
    mb.cyl_axis("FeldgrauDark", (0.0, 0.0, z_deck + 0.09), (0.0, 0.0, z_deck + 0.24), 1.32, 1.28, segs=8)

    # Ring of stacked burlap sandbags seated strictly INSIDE splinter walls (rx=1.42, ry=1.06)
    rng = random.Random(1944)
    for tier in range(2):
        rz = z_deck + 0.20 + tier * 0.185
        n_bags = 12
        for bi in range(n_bags):
            ang = 2.0 * math.pi * (bi + 0.5 * (tier % 2)) / n_bags
            if tier == 1 and abs(ang - math.pi) < 0.48:
                continue
            bx = math.cos(ang) * (1.42 + rng.uniform(-0.03, 0.03))
            by = math.sin(ang) * (1.04 + rng.uniform(-0.03, 0.03))
            bm = mb._bm("Sandbag")
            rot_z = Matrix.Rotation(ang + math.pi * 0.5, 4, "Z")
            mat4 = Matrix.Translation((bx, by, rz)) @ rot_z @ Matrix.Diagonal((0.32, 0.18, 0.115, 1.0))
            bmesh.ops.create_uvsphere(bm, u_segments=5, v_segments=3, radius=1.0, matrix=mat4)

    # Flakvierling 38 20 mm quad AA mount (oriented forward +X, elevated 32 deg)
    gz = z_deck + 0.24
    mb.cyl_axis("Feldgrau", (0.0, 0.0, gz), (0.0, 0.0, gz + 0.48), 0.34, 0.24, segs=8)
    for side in (-1.0, 1.0):
        mb.box("Feldgrau", (0.0, side * 0.30, gz + 0.72), (0.56, 0.10, 0.62))
    # Sloped armoured gun shield facing +X
    mb.box("Feldgrau", (0.42, 0.0, gz + 0.94), (0.06, 1.26, 0.96), rot_euler=(0.0, -0.26, 0.0))
    mb.box("Feldgrau", (0.35, -0.66, gz + 0.92), (0.28, 0.06, 0.88), rot_euler=(0.0, -0.22, 0.38))
    mb.box("Feldgrau", (0.35, 0.66, gz + 0.92), (0.28, 0.06, 0.88), rot_euler=(0.0, -0.22, -0.38))
    # Gunner seat supported solidly by steel bracket arm back to pedestal
    mb.box("IronDark", (-0.32, 0.0, gz + 0.56), (0.50, 0.08, 0.07))
    mb.box("IronDark", (-0.54, 0.0, gz + 0.62), (0.28, 0.34, 0.07))
    mb.box("IronDark", (-0.66, 0.0, gz + 0.84), (0.07, 0.32, 0.34))

    # Quad 20 mm barrels + receivers + drum magazines
    elev = math.radians(32.0)
    fwd = Vector((math.cos(elev), 0.0, math.sin(elev)))
    up = Vector((-math.sin(elev), 0.0, math.cos(elev)))
    pivot = Vector((0.08, 0.0, gz + 0.96))
    for dy in (-0.28, 0.28):
        for du in (-0.16, 0.16):
            org = pivot + Vector((0.0, dy, 0.0)) + up * du
            mb.cyl_axis("Gunmetal", tuple(org - fwd * 0.35), tuple(org + fwd * 0.28), 0.055, 0.048, segs=6)
            mb.cyl_axis("Gunmetal", tuple(org + fwd * 0.26), tuple(org + fwd * 1.48), 0.032, 0.022, segs=6)
            mb.cyl_axis("Gunmetal", tuple(org + fwd * 1.46), tuple(org + fwd * 1.62), 0.040, 0.032, segs=6)
            # Side 20-round box magazine
            mag_off = Vector((0.0, (0.14 if dy > 0 else -0.14), 0.0))
            mb.box("FeldgrauDark", tuple(org + mag_off), (0.28, 0.18, 0.14), rot_euler=(0.0, -elev, 0.0))

    # Fore & aft strapped ammunition crates & shell boxes (all solidly seated!)
    crate_specs = [
        (-4.2, -0.78, 0.0, (0.95, 0.62, 0.44), "AmmoCrate"),
        (-4.1, 0.66, 0.0, (1.10, 0.72, 0.46), "Feldgrau"),
        (-3.2, -0.58, 0.0, (0.72, 0.56, 0.36), "AmmoCrate"),
        (-4.1, 0.66, 0.46, (0.64, 0.52, 0.34), "AmmoCrate"),
        (3.5, -0.72, 0.0, (0.98, 0.68, 0.44), "Feldgrau"),
        (3.6, 0.68, 0.0, (1.06, 0.62, 0.44), "AmmoCrate"),
        (4.5, 0.02, 0.0, (0.78, 1.38, 0.44), "AmmoCrate"),
        (3.5, -0.72, 0.44, (0.68, 0.50, 0.32), "AmmoCrate"),
    ]
    for cx, cy, z_base, sz, mat in crate_specs:
        mb.box(mat, (cx, cy, z_deck + 0.09 + z_base + sz[2] * 0.5), sz)

    mb.finalize(smooth_mats={"Gunmetal", "SteelTyre"})
    return {"Gunmetal", "SteelTyre"}


BUILDERS = {
    "boxcar-g10": build_boxcar_g10,
    "tankcar-zas": build_tankcar_zas,
    "tender-br52": build_tender_br52,
    "armored-gun-car": build_armored_gun_car,
    "flak-flatcar": build_flak_flatcar,
}


def scene_bounds(objs: list[bpy.types.Object]) -> tuple[Vector, Vector]:
    mn = Vector((1e18, 1e18, 1e18))
    mx = Vector((-1e18, -1e18, -1e18))
    for o in objs:
        for v in o.data.vertices:
            c = v.co
            mn.x, mn.y, mn.z = min(mn.x, c.x), min(mn.y, c.y), min(mn.z, c.z)
            mx.x, mx.y, mx.z = max(mx.x, c.x), max(mx.y, c.y), max(mx.z, c.z)
    return mn, mx


def export_and_verify(slug: str, out_glb: Path) -> dict[str, object]:
    target_len, min_tris, max_tris, max_bytes = BUDGETS[slug]
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    mn, mx = scene_bounds(meshes)
    # Snap lowest wheel tread vertex strictly to Z = 0.0 and centre X/Y.
    cx = 0.5 * (mn.x + mx.x)
    cy = 0.5 * (mn.y + mx.y)
    shift = Matrix.Translation((-cx, -cy, -mn.z))
    for o in meshes:
        o.data.transform(shift)
        o.data.update()
        o.data.validate(verbose=False)

    mn, mx = scene_bounds(meshes)
    sz = mx - mn
    out_glb.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(out_glb),
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_normals=True,
        export_texcoords=False,
        export_materials="EXPORT",
    )

    n_bytes = out_glb.stat().st_size
    with out_glb.open("rb") as fp:
        magic, ver, _ = struct.unpack("<4sII", fp.read(12))
        clen, _ = struct.unpack("<II", fp.read(8))
        gltf = json.loads(fp.read(clen).decode("utf-8"))
    assert magic == b"glTF" and ver == 2
    n_imgs = len(gltf.get("images", []))
    n_tex = len(gltf.get("textures", []))
    acc = gltf.get("accessors", [])
    tris = sum(acc[pr["indices"]]["count"] // 3 for m in gltf.get("meshes", []) for pr in m.get("primitives", []) if pr.get("mode", 4) == 4)
    pos_accs = [acc[pr["attributes"]["POSITION"]] for m in gltf.get("meshes", []) for pr in m.get("primitives", [])]
    gmin = [round(min(a["min"][i] for a in pos_accs), 3) for i in range(3)]
    gmax = [round(max(a["max"][i] for a in pos_accs), 3) for i in range(3)]
    print(f"[{slug}] {tris:,} tris, {n_bytes:,} bytes, imgs={n_imgs}, tex={n_tex}, "
          f"lenX={sz.x:.2f}m (target {target_len:.2f}m), widY={sz.y:.2f}m, hZ={sz.z:.2f}m, "
          f"glTF_min={gmin}, glTF_max={gmax}")
    assert n_imgs == 0 and n_tex == 0, f"{slug}: texture leak!"
    assert n_bytes <= max_bytes, f"{slug}: {n_bytes} > {max_bytes}"
    assert abs(gmin[1]) <= 0.005, f"{slug}: railhead Y={gmin[1]} != 0"
    assert abs(sz.x - target_len) <= 0.15, f"{slug}: length {sz.x:.2f} != {target_len:.2f}"
    assert min_tris <= tris <= max_tris, f"{slug}: tris {tris} outside [{min_tris}, {max_tris}]"
    return {"slug": slug, "tris": tris, "bytes": n_bytes, "images": n_imgs, "gltf_min": gmin, "gltf_max": gmax, "size_xyz": [round(sz.x, 2), round(sz.y, 2), round(sz.z, 2)]}


def render_sanity(slug: str, render_dir: Path) -> None:
    render_dir.mkdir(parents=True, exist_ok=True)
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    mn, mx = scene_bounds(meshes)
    sz = mx - mn
    ctr = (mn + mx) * 0.5
    md = max(sz.x, sz.y, sz.z)

    # Translucent railhead reference slab at Z = 0 (added strictly after export).
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0.0, 0.0, -0.04)) @ Matrix.Diagonal((md * 1.4, 3.6, 0.08, 1.0)))
    gm = bpy.data.meshes.new("_RailRef")
    bm.to_mesh(gm); bm.free()
    gmat = bpy.data.materials.new("_RailRefMat"); gmat.use_nodes = True
    gmat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.36, 0.34, 0.31, 1.0)
    gmat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.92
    gm.materials.append(gmat)
    go = bpy.data.objects.new("_RailRef", gm); bpy.context.scene.collection.objects.link(go)
    # Two thin steel rail strips at y = +/- 0.7175 m so gauge seating reads instantly!
    for side in (-1.0, 1.0):
        rbm = bmesh.new()
        bmesh.ops.create_cube(rbm, size=1.0, matrix=Matrix.Translation((0.0, side * HALF_GAUGE, -0.02)) @ Matrix.Diagonal((md * 1.4, 0.07, 0.04, 1.0)))
        rm = bpy.data.meshes.new(f"_Rail{side}")
        rbm.to_mesh(rm); rbm.free()
        rmat = bpy.data.materials.new(f"_RailMat{side}"); rmat.use_nodes = True
        bsdf = rmat.node_tree.nodes["Principled BSDF"]
        bsdf.inputs["Base Color"].default_value = (0.55, 0.56, 0.58, 1.0)
        bsdf.inputs["Metallic"].default_value = 0.85
        bsdf.inputs["Roughness"].default_value = 0.35
        rm.materials.append(rmat)
        ro = bpy.data.objects.new(f"_Rail{side}", rm); bpy.context.scene.collection.objects.link(ro)

    scene = bpy.context.scene
    scene.render.engine, scene.cycles.device, scene.cycles.samples = "CYCLES", "CPU", 16
    scene.cycles.use_denoising, scene.cycles.max_bounces = False, 2
    scene.render.resolution_x, scene.render.resolution_y, scene.render.image_settings.file_format = 960, 540, "PNG"
    scene.world = bpy.data.worlds.new("W"); scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value, bg.inputs["Strength"].default_value = (0.76, 0.82, 0.89, 1.0), 1.15
    ld = bpy.data.lights.new("Sun", type="SUN"); ld.energy = 3.2
    lo = bpy.data.objects.new("Sun", ld); lo.rotation_euler = (0.62, 0.25, -0.72)
    scene.collection.objects.link(lo)
    cd = bpy.data.cameras.new("Cam"); cd.type = "ORTHO"; cd.clip_start, cd.clip_end = 0.1, md * 8.0
    co = bpy.data.objects.new("Cam", cd); scene.collection.objects.link(co); scene.camera = co
    dist = md * 2.2

    def shoot(name: str, pos: Vector, target: Vector, ortho_scale: float) -> None:
        co.location, cd.ortho_scale = pos, ortho_scale
        co.rotation_euler = (target - pos).normalized().to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(render_dir / f"{slug}_{name}.png")
        bpy.ops.render.render(write_still=True)

    shoot("side", ctr + Vector((0.0, -dist, 0.0)), ctr, md * 1.18)          # +X forward on RIGHT
    shoot("front", ctr + Vector((dist, 0.0, 0.0)), ctr, max(sz.y, sz.z) * 1.85)
    shoot("34", ctr + Vector((dist * 0.65, -dist * 0.62, dist * 0.34)), ctr, md * 1.08)


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=("all",) + tuple(BUILDERS.keys()), default="all")
    parser.add_argument("--render-dir", type=Path, default=None)
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)

    targets = list(BUILDERS.keys()) if args.only == "all" else [args.only]
    results = []
    for slug in targets:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        BUILDERS[slug]()
        res = export_and_verify(slug, args.out_dir / f"{slug}.glb")
        results.append(res)
        if args.render_dir is not None:
            render_sanity(slug, args.render_dir)
    print("SUMMARY:", json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
