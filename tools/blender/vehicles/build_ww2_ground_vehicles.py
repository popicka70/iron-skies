"""Build 12 original ADR-0015 procedural WW2 ground-vehicle GLBs for Iron Skies.

100% project-original procedural Blender meshes with colour-only Principled BSDF
materials (ZERO embedded images/textures, ADR-0015 protected art):
  1. kubelwagen-82.glb     (3.74 m)  VW Type 82 Kübelwagen staff car
  2. opel-blitz-tanker.glb (6.40 m)  Kfz.385 Opel Blitz aviation fuel tanker
  3. sdkfz-251.glb         (5.80 m)  Sd.Kfz. 251 Hanomag armored half-track
  4. sdkfz-7.glb           (6.85 m)  Sd.Kfz. 7 8-ton artillery prime mover half-track
  5. panzer-iv-h.glb       (6.85 m)  Panzerkampfwagen IV Ausf. H w/ Schürzen & KwK 40
  6. wirbelwind.glb        (5.92 m)  Flakpanzer IV Wirbelwind w/ quad 20 mm Flakvierling
  7. civ-sedan-1939.glb    (4.30 m)  1939 European fastback touring sedan
  8. willys-mb.glb         (3.36 m)  Willys MB 1/4-ton Jeep (replaces excluded download)
  9. bedford-bowser.glb    (6.10 m)  RAF Bedford QL forward-control fuel bowser
 10. m3-halftrack.glb      (6.17 m)  US M3 armored personnel half-track
 11. sherman-m4.glb        (6.45 m)  US M4A3 Sherman medium tank
 12. tiger-i.glb           (7.85 m)  Panzerkampfwagen VI Tiger I heavy tank

Coordinate convention (matching GroundVehicleRenderer.cs and adapt_ccby_ground.py):
  - Blender: +X forward (nose), +Z up, -Y right, tyre/track bottom at Z = 0.0,
             hull centred near X = 0 and Y = 0.
  - glTF Y-up export: +X forward, +Y up, +Z right, ground contact at Y = 0.0.

Usage:
  flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
      --python tools/blender/vehicles/build_ww2_ground_vehicles.py -- \\
      --only all --render-dir /tmp/ground-sanity
"""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = ROOT / "game" / "assets" / "vehicles" / "ground"

# Original ADR-0015 colour-only Principled BSDF materials (linear RGB, Roughness, Metallic).
PALETTE: dict[str, tuple[tuple[float, float, float], float, float]] = {
    "Dunkelgelb":     ((0.355, 0.295, 0.165), 0.76, 0.14),  # RAL 7028 Normandy yellow-ochre
    "DunkelgelbDark": ((0.245, 0.205, 0.118), 0.80, 0.16),  # Shaded panels / stowage / skirts
    "CamoGreen":      ((0.125, 0.175, 0.092), 0.78, 0.12),  # RAL 6003 Olivgrün camo accent
    "CamoBrown":      ((0.185, 0.082, 0.052), 0.80, 0.12),  # RAL 8017 Rotbraun camo accent
    "Feldgrau":       ((0.145, 0.165, 0.125), 0.76, 0.18),  # Wehrmacht field grey
    "PanzerGrey":     ((0.118, 0.130, 0.144), 0.70, 0.24),  # RAL 7021 dark grey
    "AlliedOlive":    ((0.135, 0.172, 0.095), 0.76, 0.16),  # US/Allied OD No. 9
    "AlliedOliveDark":((0.088, 0.114, 0.062), 0.80, 0.18),  # Shaded OD trim / chassis
    "RafBlueGrey":    ((0.105, 0.130, 0.155), 0.72, 0.20),  # RAF bowser accent
    "SedanBody":      ((0.062, 0.082, 0.118), 0.42, 0.28),  # 1939 dark navy touring lacquer
    "SedanRoof":      ((0.048, 0.062, 0.088), 0.48, 0.22),
    "ChromeTrim":     ((0.520, 0.540, 0.560), 0.24, 0.90),
    "CanvasKhaki":    ((0.310, 0.275, 0.188), 0.92, 0.02),  # Wehrmacht canvas
    "AlliedCanvas":   ((0.225, 0.235, 0.155), 0.92, 0.02),
    "RubberTyre":     ((0.024, 0.025, 0.027), 0.88, 0.04),
    "TrackSteel":     ((0.068, 0.064, 0.058), 0.64, 0.62),
    "ChassisBlack":   ((0.032, 0.034, 0.038), 0.72, 0.42),
    "IronDark":       ((0.062, 0.066, 0.074), 0.56, 0.66),
    "Gunmetal":       ((0.072, 0.078, 0.088), 0.42, 0.82),
    "CabGlass":       ((0.022, 0.038, 0.048), 0.16, 0.65),
    "InteriorDark":   ((0.026, 0.024, 0.022), 0.90, 0.08),
    "SeatLeather":    ((0.135, 0.072, 0.038), 0.76, 0.04),
    "WoodCrate":      ((0.190, 0.138, 0.080), 0.88, 0.03),
    "LampGlass":      ((0.460, 0.420, 0.300), 0.20, 0.12),
    "TailRed":        ((0.360, 0.035, 0.025), 0.30, 0.08),
}

BUDGETS: dict[str, tuple[float, int, int, int]] = {
    # slug: (expected_length_m, min_tris, max_tris, max_bytes)
    "kubelwagen-82":     (3.74, 800, 4500, 400_000),
    "opel-blitz-tanker": (6.40, 1200, 5500, 450_000),
    "sdkfz-251":         (5.80, 1400, 6000, 500_000),
    "sdkfz-7":           (6.85, 1400, 6000, 500_000),
    "panzer-iv-h":       (6.95, 1800, 7500, 600_000),
    "wirbelwind":        (5.92, 1800, 7500, 600_000),
    "civ-sedan-1939":    (4.30, 900, 4500, 400_000),
    "willys-mb":         (3.36, 900, 4500, 400_000),
    "bedford-bowser":    (6.10, 1200, 5500, 450_000),
    "m3-halftrack":      (6.17, 1400, 6000, 500_000),
    "sherman-m4":        (6.45, 1200, 7000, 550_000),
    "tiger-i":           (7.85, 1200, 7500, 600_000),
}


class MeshBuilder:
    """Multi-material bmesh builder outputting one clean object per material."""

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
            mat4 = (
                mat4
                @ Matrix.Rotation(rot_euler[2], 4, "Z")
                @ Matrix.Rotation(rot_euler[1], 4, "Y")
                @ Matrix.Rotation(rot_euler[0], 4, "X")
            )
        mat4 = mat4 @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
        res = bmesh.ops.create_cube(bm, size=1.0, matrix=mat4)
        if bevel > 0.0:
            verts = res["verts"]
            edges = list({e for v in verts for e in v.link_edges})
            bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=1, affect="EDGES", clamp_overlap=True)

    def prism_yz(self, mat: str, x0: float, x1: float, yz_pts: list[tuple[float, float]]) -> None:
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
        bm = self._bm(mat)
        r0 = [bm.verts.new((x, y0, z)) for x, z in xz_pts]
        r1 = [bm.verts.new((x, y1, z)) for x, z in xz_pts]
        bm.faces.new(r0)
        bm.faces.new(list(reversed(r1)))
        n = len(xz_pts)
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new([r0[i], r1[i], r1[j], r0[j]])

    def prism_xy(self, mat: str, z0: float, z1: float,
                 xy0: list[tuple[float, float]], xy1: list[tuple[float, float]] | None = None,
                 cap_top: bool = True, cap_bot: bool = True) -> None:
        """Extrude/loft a 2D polygon in XY from z0 to z1 (optionally tapered)."""
        if xy1 is None:
            xy1 = xy0
        bm = self._bm(mat)
        r0 = [bm.verts.new((x, y, z0)) for x, y in xy0]
        r1 = [bm.verts.new((x, y, z1)) for x, y in xy1]
        if cap_bot:
            bm.faces.new(list(reversed(r0)))
        if cap_top:
            bm.faces.new(r1)
        n = len(xy0)
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new([r0[i], r0[j], r1[j], r1[i]])

    def cyl_axis(self, mat: str, p0: tuple[float, float, float], p1: tuple[float, float, float],
                 r0: float, r1: float | None = None, segs: int = 14, cap: bool = True) -> None:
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

    def oval_tank_x(self, mat: str, x0: float, x1: float, y_rad: float, z_rad: float,
                    z_center: float, segs: int = 20) -> None:
        """Horizontal elliptical cylinder along X with softly domed end caps."""
        bm = self._bm(mat)
        stations = [
            (x0 - 0.14, 0.0),
            (x0 - 0.08, 0.55),
            (x0, 0.96),
            (x0 + 0.10, 1.0),
            (x1 - 0.10, 1.0),
            (x1, 0.96),
            (x1 + 0.08, 0.55),
            (x1 + 0.14, 0.0),
        ]
        rings: list[list[bmesh.types.BMVert]] = []
        for x, s in stations:
            if s <= 1e-5:
                rings.append([bm.verts.new((x, 0.0, z_center))])
            else:
                ring = []
                for k in range(segs):
                    ang = 2.0 * math.pi * k / segs
                    ring.append(bm.verts.new((x, math.cos(ang) * y_rad * s, z_center + math.sin(ang) * z_rad * s)))
                rings.append(ring)
        for a, b in zip(rings, rings[1:]):
            if len(a) == 1 and len(b) > 1:
                for k in range(segs):
                    bm.faces.new([a[0], b[(k + 1) % segs], b[k]])
            elif len(a) > 1 and len(b) == 1:
                for k in range(segs):
                    bm.faces.new([a[k], a[(k + 1) % segs], b[0]])
            else:
                for k in range(segs):
                    kn = (k + 1) % segs
                    bm.faces.new([a[k], a[kn], b[kn], b[k]])

    def wheel(self, x: float, y_center: float, radius: float, width: float,
              rim_mat: str = "DunkelgelbDark", dual: bool = False, segs: int = 16) -> None:
        """Tyre + recessed wheel rim centred at (x, y_center, radius), bottom on Z=0."""
        if dual:
            offsets = (-width * 0.54, width * 0.54)
            w = width * 0.88
        else:
            offsets = (0.0,)
            w = width
        for dy in offsets:
            yc = y_center + dy
            self.cyl_axis("RubberTyre", (x, yc - w * 0.5, radius), (x, yc + w * 0.5, radius), radius, radius, segs=segs)
            self.cyl_axis(rim_mat, (x, yc - w * 0.52, radius), (x, yc + w * 0.52, radius), radius * 0.54, radius * 0.54, segs=12)
            self.cyl_axis("IronDark", (x, yc - w * 0.56, radius), (x, yc + w * 0.56, radius), radius * 0.22, radius * 0.22, segs=8)

    def wheel_pair(self, x: float, half_track: float, radius: float, width: float,
                   rim_mat: str = "DunkelgelbDark", dual: bool = False) -> None:
        self.wheel(x, -half_track, radius, width, rim_mat=rim_mat, dual=dual)
        self.wheel(x, half_track, radius, width, rim_mat=rim_mat, dual=dual)
        self.cyl_axis("ChassisBlack", (x, -half_track, radius), (x, half_track, radius), radius * 0.14, segs=8)

    def track_run(self, x_rear: float, x_front: float, y_center: float, width: float,
                  height: float, n_wheels: int, wheel_r: float, rim_mat: str,
                  front_sprocket_z: float | None = None, rear_idler_z: float | None = None) -> None:
        """Realistic tracked suspension side assembly with bottom at Z=0."""
        fz = front_sprocket_z if front_sprocket_z is not None else height * 0.62
        rz = rear_idler_z if rear_idler_z is not None else height * 0.56
        # Closed polygonal track silhouette slightly wider than wheels
        t_thick = 0.075
        pts = [
            (x_rear + 0.18, 0.0),
            (x_front - 0.18, 0.0),
            (x_front + 0.12, fz - 0.12),
            (x_front + 0.10, fz + wheel_r * 0.88),
            (x_front - 0.22, height),
            (x_rear + 0.22, height * 0.96),
            (x_rear - 0.10, rz + wheel_r * 0.80),
            (x_rear - 0.12, rz - 0.12),
        ]
        self.prism_xz("TrackSteel", y_center - width * 0.5, y_center + width * 0.5, pts)
        # Inner dark cavity backing
        self.box("ChassisBlack", ((x_rear + x_front) * 0.5, y_center, height * 0.46),
                 ((x_front - x_rear) * 0.86, width * 0.72, height * 0.68))
        # Road wheels slightly proud of track face
        span = (x_front - 0.42) - (x_rear + 0.42)
        for i in range(n_wheels):
            frac = i / max(1, n_wheels - 1)
            wx = (x_rear + 0.42) + span * frac
            self.cyl_axis(
                "RubberTyre",
                (wx, y_center - width * 0.54, wheel_r + t_thick * 0.5),
                (wx, y_center + width * 0.54, wheel_r + t_thick * 0.5),
                wheel_r, wheel_r, segs=12,
            )
            self.cyl_axis(
                rim_mat,
                (wx, y_center - width * 0.57, wheel_r + t_thick * 0.5),
                (wx, y_center + width * 0.57, wheel_r + t_thick * 0.5),
                wheel_r * 0.72, wheel_r * 0.72, segs=10,
            )
        # Front drive sprocket & rear idler
        self.cyl_axis("IronDark", (x_front - 0.06, y_center - width * 0.58, fz), (x_front - 0.06, y_center + width * 0.58, fz), wheel_r * 0.95, segs=12)
        self.cyl_axis("IronDark", (x_rear + 0.06, y_center - width * 0.56, rz), (x_rear + 0.06, y_center + width * 0.56, rz), wheel_r * 0.86, segs=12)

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
            me = bpy.data.meshes.new(name)
            bm.to_mesh(me)
            bm.free()
            me.materials.append(mats[name])
            smooth = name in smooth_mats
            for p in me.polygons:
                p.use_smooth = smooth
            me.update()
            obj = bpy.data.objects.new(name, me)
            bpy.context.scene.collection.objects.link(obj)
            objs.append(obj)
        return objs


# ---------------------------------------------------------------------------
# 1. VW Type 82 Kübelwagen (3.74 m)
# ---------------------------------------------------------------------------
def build_kubelwagen_82() -> None:
    mb = MeshBuilder()
    # Wheels (wheelbase 2.40 m, half_track 0.68 m, radius 0.34 m)
    mb.wheel_pair(1.16, 0.68, 0.34, 0.19, rim_mat="DunkelgelbDark")
    mb.wheel_pair(-1.24, 0.68, 0.34, 0.19, rim_mat="DunkelgelbDark")
    # Under-pan chassis
    mb.box("ChassisBlack", (0.0, 0.0, 0.34), (3.42, 1.18, 0.14))
    # Lower body tub with sloped nose and boxy rear engine bay
    body_profile = [
        (-1.82, 0.42), (1.42, 0.42), (1.84, 0.56), (1.84, 0.80),
        (1.06, 1.06), (0.64, 1.08), (-1.78, 1.08), (-1.82, 0.78),
    ]
    mb.prism_xz("Dunkelgelb", -0.68, 0.68, body_profile)
    # Recessed open cockpit tub (dark floor + walls)
    mb.box("InteriorDark", (-0.18, 0.0, 0.94), (1.72, 1.18, 0.30))
    # Side doors & slight corrugation ribs
    for side in (-1.0, 1.0):
        mb.box("DunkelgelbDark", (-0.12, side * 0.69, 0.78), (1.64, 0.05, 0.48))
        # Sweeping front & rear mudguards
        mb.prism_xz("Dunkelgelb", side * 0.56 - 0.18, side * 0.56 + 0.18, [
            (0.68, 0.44), (0.76, 0.74), (1.04, 0.86), (1.42, 0.84), (1.66, 0.64), (1.62, 0.56),
            (1.36, 0.74), (1.06, 0.76), (0.80, 0.64),
        ])
        mb.prism_xz("Dunkelgelb", side * 0.56 - 0.18, side * 0.56 + 0.18, [
            (-1.74, 0.52), (-1.62, 0.82), (-1.18, 0.86), (-0.84, 0.76), (-0.74, 0.44),
            (-0.84, 0.44), (-0.94, 0.70), (-1.22, 0.76), (-1.54, 0.72), (-1.64, 0.50),
        ])
        # Running boards
        mb.box("ChassisBlack", (-0.04, side * 0.67, 0.41), (1.50, 0.22, 0.05))
    # Front and rear seats
    mb.box("SeatLeather", (0.14, -0.30, 0.96), (0.44, 0.46, 0.38))
    mb.box("SeatLeather", (0.14, 0.30, 0.96), (0.44, 0.46, 0.38))
    mb.box("SeatLeather", (-0.64, 0.0, 0.98), (0.46, 1.06, 0.42))
    # Steering wheel
    mb.cyl_axis("ChassisBlack", (0.58, 0.30, 1.02), (0.34, 0.30, 1.18), 0.03, segs=8)
    mb.cyl_axis("ChassisBlack", (0.35, 0.30, 1.17), (0.31, 0.30, 1.20), 0.16, segs=12)
    # Framed upright windscreen (slightly raked back)
    mb.box("DunkelgelbDark", (0.64, 0.0, 1.32), (0.06, 1.26, 0.48), rot_euler=(0.0, -0.18, 0.0))
    mb.box("CabGlass", (0.64, 0.0, 1.33), (0.07, 1.14, 0.38), rot_euler=(0.0, -0.18, 0.0))
    # Folded canvas soft top at rear + CamoGreen rear deck accent
    mb.box("CanvasKhaki", (-1.18, 0.0, 1.22), (0.54, 1.28, 0.28), bevel=0.04)
    mb.box("CamoGreen", (-1.52, 0.0, 1.08), (0.52, 1.26, 0.06))
    # Iconic spare tyre nestled on the sloped front hood!
    mb.cyl_axis("RubberTyre", (1.28, 0.0, 0.88), (1.40, 0.0, 1.06), 0.30, 0.30, segs=14)
    mb.cyl_axis("DunkelgelbDark", (1.27, 0.0, 0.87), (1.41, 0.0, 1.07), 0.16, 0.16, segs=10)
    # Bumpers & headlights
    mb.box("ChassisBlack", (1.85, 0.0, 0.52), (0.08, 1.38, 0.10))
    mb.box("ChassisBlack", (-1.85, 0.0, 0.50), (0.08, 1.34, 0.10))
    for side in (-1.0, 1.0):
        mb.cyl_axis("IronDark", (1.48, side * 0.54, 0.90), (1.62, side * 0.54, 0.90), 0.09, segs=10)
        mb.cyl_axis("LampGlass", (1.61, side * 0.54, 0.90), (1.64, side * 0.54, 0.90), 0.075, segs=10)
    mb.finalize(smooth_mats={"RubberTyre", "LampGlass"})


# ---------------------------------------------------------------------------
# 2. Opel Blitz Kfz.385 Fuel Tanker (6.40 m)
# ---------------------------------------------------------------------------
def build_opel_blitz_tanker() -> None:
    mb = MeshBuilder()
    # Front single & rear dual wheels (radius 0.46 m)
    mb.wheel_pair(2.10, 0.88, 0.46, 0.24, rim_mat="DunkelgelbDark")
    mb.wheel_pair(-1.60, 0.84, 0.46, 0.23, rim_mat="DunkelgelbDark", dual=True)
    # Twin chassis frame rails & crossmembers
    for side in (-1.0, 1.0):
        mb.box("ChassisBlack", (0.05, side * 0.44, 0.68), (6.05, 0.12, 0.22))
    mb.box("ChassisBlack", (3.14, 0.0, 0.66), (0.14, 1.98, 0.18))
    mb.box("ChassisBlack", (-3.08, 0.0, 0.72), (0.12, 1.96, 0.16))
    # Tapered Opel Blitz hood & radiator grille
    hood_xz = [(1.48, 0.82), (3.04, 0.82), (3.08, 1.48), (2.94, 1.62), (1.48, 1.68)]
    mb.prism_xz("Dunkelgelb", -0.52, 0.52, hood_xz)
    mb.box("IronDark", (3.09, 0.0, 1.24), (0.06, 0.82, 0.66))
    # Swept front fenders & running boards
    for side in (-1.0, 1.0):
        mb.prism_xz("Dunkelgelb", side * 0.80 - 0.26, side * 0.80 + 0.26, [
            (1.22, 0.66), (1.52, 0.66), (1.76, 1.06), (2.28, 1.12), (2.68, 0.96), (2.82, 0.74),
            (2.70, 0.70), (2.46, 0.90), (2.10, 1.00), (1.76, 0.94), (1.52, 0.58), (1.22, 0.58),
        ])
        mb.box("ChassisBlack", (0.88, side * 0.86, 0.62), (0.98, 0.34, 0.06))
        mb.cyl_axis("IronDark", (2.68, side * 0.72, 1.14), (2.86, side * 0.72, 1.14), 0.11, segs=10)
        mb.cyl_axis("LampGlass", (2.85, side * 0.72, 1.14), (2.88, side * 0.72, 1.14), 0.09, segs=10)
    # Enclosed truck cab with sloped windscreen & side windows
    cab_xz = [(0.38, 0.78), (1.54, 0.78), (1.54, 1.68), (1.32, 2.34), (0.44, 2.38), (0.38, 2.24)]
    mb.prism_xz("Dunkelgelb", -0.92, 0.92, cab_xz)
    mb.box("CabGlass", (1.44, 0.0, 1.98), (0.08, 1.56, 0.48), rot_euler=(0.0, -0.32, 0.0))
    for side in (-1.0, 1.0):
        mb.box("CabGlass", (0.94, side * 0.92, 1.98), (0.82, 0.05, 0.44))
    # Rear mudguards & spare tyre under tank
    for side in (-1.0, 1.0):
        mb.box("DunkelgelbDark", (-1.60, side * 0.96, 1.06), (1.35, 0.50, 0.06))
    # Tank cradle deck & elliptical 3,800 L aviation fuel tank
    mb.box("DunkelgelbDark", (-1.18, 0.0, 0.96), (3.12, 1.92, 0.24))
    mb.oval_tank_x("Feldgrau", -2.56, 0.16, y_rad=0.92, z_rad=0.72, z_center=1.74, segs=22)
    # 4 dark steel retaining straps around tank
    for sx in (-2.20, -1.52, -0.84, -0.18):
        mb.oval_tank_x("IronDark", sx - 0.05, sx + 0.05, y_rad=0.95, z_rad=0.75, z_center=1.74, segs=18)
    # Top catwalk & 3 raised filler hatch domes
    mb.box("IronDark", (-1.20, 0.0, 2.48), (2.56, 0.64, 0.06))
    for dx in (-2.00, -1.20, -0.40):
        mb.cyl_axis("Dunkelgelb", (dx, 0.0, 2.42), (dx, 0.0, 2.60), 0.24, 0.22, segs=12)
        mb.cyl_axis("IronDark", (dx, 0.0, 2.59), (dx, 0.0, 2.64), 0.25, 0.25, segs=12)
    # Side hose stowage tubes
    for side in (-1.0, 1.0):
        mb.cyl_axis("CamoGreen", (-2.60, side * 0.98, 1.18), (0.20, side * 0.98, 1.18), 0.11, segs=10)
    # Rear fuel pump / valve cabinet + tail lights
    mb.box("Dunkelgelb", (-2.86, 0.0, 1.50), (0.64, 1.72, 1.04), bevel=0.03)
    mb.box("IronDark", (-3.18, 0.0, 1.48), (0.04, 1.44, 0.78))
    for side in (-1.0, 1.0):
        mb.box("TailRed", (-3.19, side * 0.72, 0.96), (0.06, 0.14, 0.10))
    mb.finalize(smooth_mats={"RubberTyre", "Feldgrau", "IronDark", "LampGlass"})


# ---------------------------------------------------------------------------
# 3. Sd.Kfz. 251 Hanomag Armored Half-Track (5.80 m)
# ---------------------------------------------------------------------------
def build_sdkfz_251() -> None:
    mb = MeshBuilder()
    # Front wheels (radius 0.42 m) & long interleaved rear caterpillar tracks
    mb.wheel_pair(1.94, 0.84, 0.42, 0.22, rim_mat="DunkelgelbDark")
    for side in (-1.0, 1.0):
        mb.track_run(-2.45, 0.72, side * 0.84, width=0.34, height=0.84, n_wheels=6, wheel_r=0.31, rim_mat="DunkelgelbDark")
    mb.box("ChassisBlack", (-0.25, 0.0, 0.46), (4.85, 1.24, 0.26))

    # Iconic faceted diamond-section sloped Hanomag armored hull!
    # Station loft along X: (x, half_w_bot, z_bot, half_w_mid, z_mid, half_w_top, z_top)
    stations = [
        (-2.88, 0.62, 0.56, 0.96, 1.08, 0.66, 1.66),
        (-2.40, 0.68, 0.50, 1.04, 1.12, 0.74, 1.72),
        (0.85,  0.68, 0.50, 1.05, 1.12, 0.76, 1.74),
        (1.38,  0.62, 0.54, 0.94, 1.08, 0.66, 1.56),
        (2.58,  0.46, 0.62, 0.66, 1.04, 0.48, 1.34),
        (2.90,  0.38, 0.72, 0.48, 0.96, 0.36, 1.14),
    ]
    bm = mb._bm("Dunkelgelb")
    rings = []
    for x, wb, zb, wm, zm, wt, zt in stations:
        pts = [
            (x, -wb, zb), (x, wb, zb),
            (x, wm, zm), (x, wt, zt),
            (x, -wt, zt), (x, -wm, zm),
        ]
        rings.append([bm.verts.new(p) for p in pts])
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    for a, b in zip(rings, rings[1:]):
        for i in range(6):
            j = (i + 1) % 6
            bm.faces.new([a[i], a[j], b[j], b[i]])

    # Open-top fighting compartment recess + wooden troop benches
    mb.box("InteriorDark", (-0.84, 0.0, 1.58), (3.12, 1.28, 0.32))
    for side in (-1.0, 1.0):
        mb.box("SeatLeather", (-0.98, side * 0.50, 1.46), (2.48, 0.28, 0.14))
        # Wide flared fenders & stowage lockers along track sponsons
        mb.box("DunkelgelbDark", (-0.90, side * 0.96, 1.02), (3.25, 0.36, 0.14))
        mb.box("CamoGreen", (-0.65, side * 0.98, 1.16), (1.40, 0.24, 0.22))
        # Front armored fenders
        mb.prism_xz("Dunkelgelb", side * 0.82 - 0.20, side * 0.82 + 0.20, [
            (1.32, 0.64), (1.58, 0.98), (2.22, 1.02), (2.56, 0.82), (2.48, 0.74),
            (2.16, 0.92), (1.64, 0.90), (1.42, 0.60),
        ])
    # Forward armored driver visor hood & slits
    mb.box("DunkelgelbDark", (0.96, 0.0, 1.66), (0.68, 1.44, 0.28))
    mb.box("InteriorDark", (1.29, -0.32, 1.66), (0.04, 0.38, 0.08))
    mb.box("InteriorDark", (1.29, 0.32, 1.66), (0.04, 0.38, 0.08))
    # Forward MG-42 shield & gun barrel on cab brow
    mb.box("DunkelgelbDark", (0.72, 0.0, 1.96), (0.06, 0.68, 0.42), rot_euler=(0.0, 0.22, 0.0))
    mb.cyl_axis("Gunmetal", (0.52, 0.0, 1.98), (1.42, 0.0, 2.02), 0.032, 0.026, segs=8)
    # Rear double armored doors + bumper + headlights
    mb.box("CamoGreen", (-2.88, 0.0, 1.14), (0.06, 0.96, 0.76))
    mb.box("ChassisBlack", (2.88, 0.0, 0.64), (0.12, 1.64, 0.12))
    for side in (-1.0, 1.0):
        mb.cyl_axis("IronDark", (2.34, side * 0.76, 1.08), (2.50, side * 0.76, 1.08), 0.09, segs=10)
        mb.cyl_axis("LampGlass", (2.49, side * 0.76, 1.08), (2.52, side * 0.76, 1.08), 0.07, segs=10)
    mb.finalize(smooth_mats={"RubberTyre", "Gunmetal", "LampGlass"})


# ---------------------------------------------------------------------------
# 4. Sd.Kfz. 7 8-ton Artillery Prime Mover Half-Track (6.85 m)
# ---------------------------------------------------------------------------
def build_sdkfz_7() -> None:
    mb = MeshBuilder()
    # Large front tyres & long heavy rear half-track bogie
    mb.wheel_pair(2.38, 0.94, 0.48, 0.25, rim_mat="Feldgrau")
    for side in (-1.0, 1.0):
        mb.track_run(-2.80, 0.92, side * 0.92, width=0.40, height=0.92, n_wheels=7, wheel_r=0.36, rim_mat="Feldgrau")
    mb.box("ChassisBlack", (-0.15, 0.0, 0.52), (6.30, 1.44, 0.28))
    mb.box("ChassisBlack", (3.36, 0.0, 0.62), (0.14, 2.04, 0.16))
    # Long Wehrmacht radiator & hood
    mb.prism_xz("Dunkelgelb", -0.58, 0.58, [
        (1.24, 0.76), (3.24, 0.76), (3.32, 1.54), (3.18, 1.68), (1.24, 1.76),
    ])
    mb.box("IronDark", (3.33, 0.0, 1.24), (0.06, 0.92, 0.74))
    # Open theatre-seating crew compartment (3 bench rows) + rear ammo locker
    mb.box("Dunkelgelb", (-0.64, 0.0, 1.24), (3.84, 2.18, 0.72), bevel=0.03)
    mb.box("InteriorDark", (-0.42, 0.0, 1.52), (3.20, 1.88, 0.26))
    for bx in (0.64, -0.32, -1.28):
        mb.box("SeatLeather", (bx, 0.0, 1.64), (0.44, 1.84, 0.36))
    # Rear covered ammunition locker & folded canvas hoop frame
    mb.box("DunkelgelbDark", (-2.68, 0.0, 1.56), (1.36, 2.18, 1.12), bevel=0.03)
    mb.box("CanvasKhaki", (-2.64, 0.0, 2.34), (1.18, 2.14, 0.52), bevel=0.06)
    # Windshield frame & glass
    mb.box("DunkelgelbDark", (1.22, 0.0, 2.02), (0.07, 1.98, 0.56), rot_euler=(0.0, -0.14, 0.0))
    mb.box("CabGlass", (1.22, 0.0, 2.04), (0.08, 1.82, 0.44), rot_euler=(0.0, -0.14, 0.0))
    # Sweeping fenders & headlights
    for side in (-1.0, 1.0):
        mb.box("DunkelgelbDark", (-0.95, side * 1.04, 1.00), (3.92, 0.44, 0.10))
        mb.prism_xz("Dunkelgelb", side * 0.92 - 0.24, side * 0.92 + 0.24, [
            (1.36, 0.72), (1.84, 1.12), (2.68, 1.14), (3.08, 0.88), (2.96, 0.80),
            (2.60, 1.04), (1.92, 1.04), (1.48, 0.66),
        ])
        mb.cyl_axis("IronDark", (2.82, side * 0.82, 1.24), (3.00, side * 0.82, 1.24), 0.11, segs=10)
        mb.cyl_axis("LampGlass", (2.99, side * 0.82, 1.24), (3.02, side * 0.82, 1.24), 0.09, segs=10)
    mb.finalize(smooth_mats={"RubberTyre", "CanvasKhaki", "LampGlass"})


# ---------------------------------------------------------------------------
# Shared Panzer IV Hull Helper (for Panzer IV Ausf. H and Wirbelwind)
# ---------------------------------------------------------------------------
def _add_panzer_iv_chassis(mb: MeshBuilder, add_hull_skirts: bool) -> None:
    # Wide Panzer IV tracks & 8 road wheels per side
    for side in (-1.0, 1.0):
        mb.track_run(-2.78, 2.74, side * 1.18, width=0.44, height=0.98, n_wheels=8, wheel_r=0.28, rim_mat="DunkelgelbDark")
    # Lower armored tub
    mb.box("DunkelgelbDark", (-0.02, 0.0, 0.72), (5.52, 1.92, 0.66))
    # Upper stepped superstructure hull + glacis + engine deck
    hull_xz = [
        (-2.86, 0.88), (2.62, 0.88), (2.88, 1.14), (2.76, 1.26),
        (1.94, 1.34), (1.76, 1.66), (-2.68, 1.66), (-2.88, 1.38),
    ]
    mb.prism_xz("Dunkelgelb", -1.16, 1.16, hull_xz)
    # Track fenders + camo stripe accents
    for side in (-1.0, 1.0):
        mb.box("DunkelgelbDark", (-0.02, side * 1.24, 1.06), (5.76, 0.48, 0.08))
        mb.box("CamoGreen", (-0.85, side * 1.18, 1.44), (1.40, 0.06, 0.32))
    # Engine deck louvers & rear muffler cylinder
    mb.box("IronDark", (-1.82, 0.0, 1.68), (1.28, 1.68, 0.06))
    mb.cyl_axis("IronDark", (-2.96, -0.78, 1.12), (-2.96, 0.78, 1.12), 0.14, segs=10)
    # Driver visor & hull MG port
    mb.box("IronDark", (1.84, 0.44, 1.50), (0.14, 0.34, 0.14))
    mb.cyl_axis("Gunmetal", (1.78, -0.44, 1.50), (2.22, -0.44, 1.50), 0.04, segs=8)
    # Spaced Schürzen hull armor skirts (Ausf. H signature!)
    if add_hull_skirts:
        for side in (-1.0, 1.0):
            mb.box("Dunkelgelb", (-0.08, side * 1.46, 0.94), (4.60, 0.05, 0.72))
            mb.box("CamoBrown", (0.72, side * 1.48, 0.94), (1.25, 0.04, 0.64))
            mb.box("CamoGreen", (-1.15, side * 1.48, 0.94), (1.35, 0.04, 0.64))


# ---------------------------------------------------------------------------
# 5. Panzerkampfwagen IV Ausf. H (hull 5.92 m, total ~6.95 m w/ 75 mm KwK 40)
# ---------------------------------------------------------------------------
def build_panzer_iv_h() -> None:
    mb = MeshBuilder()
    _add_panzer_iv_chassis(mb, add_hull_skirts=True)
    # Angular Panzer IV turret + rear Rommelkiste stowage bin
    turret_bot = [(-0.96, -0.82), (0.92, -0.74), (1.08, -0.46), (1.08, 0.46), (0.92, 0.74), (-0.96, 0.82)]
    turret_top = [(-0.84, -0.68), (0.82, -0.60), (0.96, -0.38), (0.96, 0.38), (0.82, 0.60), (-0.84, 0.68)]
    mb.prism_xy("Dunkelgelb", 1.66, 2.36, turret_bot, turret_top)
    mb.box("DunkelgelbDark", (-1.22, 0.0, 2.04), (0.50, 1.24, 0.56))
    # Spaced turret Schürzen side/rear skirts
    for side in (-1.0, 1.0):
        mb.box("Dunkelgelb", (-0.18, side * 1.02, 2.02), (1.96, 0.05, 0.68))
        mb.box("CamoGreen", (-0.32, side * 1.04, 2.02), (0.82, 0.04, 0.60))
    # Commander's cupola
    mb.cyl_axis("DunkelgelbDark", (-0.42, 0.0, 2.35), (-0.42, 0.0, 2.66), 0.34, 0.31, segs=12)
    # Mantlet + long 75 mm KwK 40 L/48 barrel + double-baffle muzzle brake
    mb.box("DunkelgelbDark", (1.16, 0.0, 2.04), (0.36, 0.96, 0.46), bevel=0.04)
    mb.cyl_axis("Gunmetal", (1.28, 0.0, 2.06), (3.88, 0.0, 2.06), 0.075, 0.055, segs=12)
    mb.cyl_axis("IronDark", (3.82, 0.0, 2.06), (4.06, 0.0, 2.06), 0.115, 0.115, segs=12)
    mb.finalize(smooth_mats={"Gunmetal", "IronDark", "RubberTyre"})


# ---------------------------------------------------------------------------
# 6. Flakpanzer IV Wirbelwind (5.92 m, octagonal turret + quad 20 mm Flak)
# ---------------------------------------------------------------------------
def build_wirbelwind() -> None:
    mb = MeshBuilder()
    _add_panzer_iv_chassis(mb, add_hull_skirts=False)
    # Iconic 9-sided open-top flared armored turret (Wirbelwind!)
    n = 9
    r_base, r_mid, r_top = 0.88, 1.18, 0.98
    ring_b, ring_m, ring_t = [], [], []
    for i in range(n):
        ang = 2.0 * math.pi * i / n + math.pi / n
        c, s = math.cos(ang), math.sin(ang)
        ring_b.append((0.06 + c * r_base, s * r_base))
        ring_m.append((0.06 + c * r_mid, s * r_mid))
        ring_t.append((0.06 + c * r_top, s * r_top))
    mb.prism_xy("Dunkelgelb", 1.66, 2.08, ring_b, ring_m, cap_top=False, cap_bot=True)
    mb.prism_xy("CamoGreen", 2.08, 2.58, ring_m, ring_t, cap_top=False, cap_bot=False)
    # Recessed dark turret interior + inner rim
    mb.cyl_axis("InteriorDark", (0.06, 0.0, 1.72), (0.06, 0.0, 2.34), 0.82, 0.86, segs=12)
    # Quad 20 mm Flakvierling 38 breech block & 4 elevated barrels (28 deg elevation!)
    mb.box("IronDark", (0.14, 0.0, 2.26), (0.68, 0.72, 0.56))
    elev = math.radians(28.0)
    dx = math.cos(elev) * 1.95
    dz = math.sin(elev) * 1.95
    for dy, dz0 in ((-0.26, 0.16), (0.26, 0.16), (-0.26, -0.14), (0.26, -0.14)):
        p0 = (0.34, dy, 2.32 + dz0)
        p1 = (p0[0] + dx, dy, p0[2] + dz)
        mb.cyl_axis("Gunmetal", p0, p1, 0.036, 0.024, segs=8)
        # Flash hider cone
        mb.cyl_axis("IronDark", (p1[0] - 0.10 * math.cos(elev), dy, p1[2] - 0.10 * math.sin(elev)), p1, 0.028, 0.044, segs=8)
    mb.finalize(smooth_mats={"Gunmetal", "IronDark", "RubberTyre"})


# ---------------------------------------------------------------------------
# 7. Period 1939 European Touring Sedan (4.30 m)
# ---------------------------------------------------------------------------
def build_civ_sedan_1939() -> None:
    mb = MeshBuilder()
    mb.wheel_pair(1.36, 0.68, 0.34, 0.17, rim_mat="ChromeTrim")
    mb.wheel_pair(-1.32, 0.68, 0.34, 0.17, rim_mat="ChromeTrim")
    mb.box("ChassisBlack", (0.0, 0.0, 0.34), (4.06, 1.24, 0.14))
    # Sculpted 1939 fastback profile
    body_xz = [
        (-2.12, 0.44), (1.92, 0.42), (2.10, 0.64), (2.06, 1.00),
        (1.06, 1.12), (0.64, 1.52), (-0.72, 1.54), (-1.52, 1.18), (-2.12, 0.92),
    ]
    mb.prism_xz("SedanBody", -0.68, 0.68, body_xz)
    # Teardrop front & rear fenders + running boards
    for side in (-1.0, 1.0):
        mb.prism_xz("SedanBody", side * 0.66 - 0.16, side * 0.66 + 0.16, [
            (0.68, 0.38), (0.96, 0.84), (1.58, 0.88), (2.04, 0.66), (1.96, 0.50),
            (1.52, 0.72), (1.02, 0.70), (0.76, 0.38),
        ])
        mb.prism_xz("SedanBody", side * 0.66 - 0.16, side * 0.66 + 0.16, [
            (-2.06, 0.46), (-1.74, 0.86), (-1.02, 0.88), (-0.64, 0.38),
            (-0.78, 0.38), (-1.08, 0.72), (-1.66, 0.72), (-1.96, 0.44),
        ])
        mb.box("ChassisBlack", (0.02, side * 0.70, 0.38), (1.48, 0.20, 0.05))
        # Side window strip
        mb.box("CabGlass", (-0.08, side * 0.69, 1.28), (1.38, 0.04, 0.34))
    # Windshield, rear glass, chrome grille, bumpers, headlights
    mb.box("CabGlass", (0.84, 0.0, 1.30), (0.06, 1.18, 0.42), rot_euler=(0.0, -0.58, 0.0))
    mb.box("CabGlass", (-1.12, 0.0, 1.32), (0.06, 1.10, 0.34), rot_euler=(0.0, 0.62, 0.0))
    mb.box("ChromeTrim", (2.09, 0.0, 0.80), (0.06, 0.68, 0.42))
    mb.box("ChromeTrim", (2.14, 0.0, 0.44), (0.08, 1.56, 0.10))
    mb.box("ChromeTrim", (-2.15, 0.0, 0.44), (0.08, 1.52, 0.10))
    for side in (-1.0, 1.0):
        mb.cyl_axis("SedanRoof", (1.76, side * 0.56, 0.88), (1.96, side * 0.56, 0.88), 0.09, segs=10)
        mb.cyl_axis("LampGlass", (1.95, side * 0.56, 0.88), (1.98, side * 0.56, 0.88), 0.075, segs=10)
    mb.finalize(smooth_mats={"SedanBody", "RubberTyre", "ChromeTrim", "LampGlass"})


# ---------------------------------------------------------------------------
# 8. Willys MB 1/4-ton Jeep (3.36 m, 100% original ADR-0015)
# ---------------------------------------------------------------------------
def build_willys_mb() -> None:
    mb = MeshBuilder()
    mb.wheel_pair(1.04, 0.64, 0.36, 0.19, rim_mat="AlliedOliveDark")
    mb.wheel_pair(-1.00, 0.64, 0.36, 0.19, rim_mat="AlliedOliveDark")
    mb.box("ChassisBlack", (0.0, 0.0, 0.36), (3.18, 1.08, 0.14))
    # Front bumper & vertical slotted Willys grille
    mb.box("AlliedOliveDark", (1.66, 0.0, 0.48), (0.10, 1.44, 0.12))
    mb.box("AlliedOlive", (1.52, 0.0, 0.80), (0.10, 1.04, 0.56))
    for gy in (-0.32, -0.22, -0.11, 0.0, 0.11, 0.22, 0.32):
        mb.box("InteriorDark", (1.58, gy, 0.80), (0.03, 0.045, 0.34))
    for side in (-1.0, 1.0):
        mb.cyl_axis("LampGlass", (1.55, side * 0.44, 0.84), (1.59, side * 0.44, 0.84), 0.075, segs=10)
    # Flat hood + flat flared front fenders + rear body tub
    mb.box("AlliedOlive", (0.98, 0.0, 0.84), (1.06, 1.04, 0.52), bevel=0.03)
    for side in (-1.0, 1.0):
        mb.prism_xz("AlliedOlive", side * 0.66 - 0.18, side * 0.66 + 0.18, [
            (0.46, 0.50), (0.64, 0.90), (1.42, 0.90), (1.56, 0.72), (1.50, 0.66),
            (1.36, 0.82), (0.68, 0.82), (0.54, 0.48),
        ])
    mb.box("AlliedOlive", (-0.54, 0.0, 0.78), (2.06, 1.48, 0.64))
    mb.box("InteriorDark", (-0.42, 0.0, 0.94), (1.76, 1.24, 0.38))
    # Front & rear olive-canvas seats
    mb.box("AlliedCanvas", (-0.06, -0.32, 0.98), (0.44, 0.46, 0.44))
    mb.box("AlliedCanvas", (-0.06, 0.32, 0.98), (0.44, 0.46, 0.44))
    mb.box("AlliedCanvas", (-0.98, 0.0, 0.98), (0.42, 1.08, 0.44))
    # Upright framed split windshield
    mb.box("AlliedOliveDark", (0.44, 0.0, 1.38), (0.06, 1.32, 0.54), rot_euler=(0.0, -0.16, 0.0))
    mb.box("CabGlass", (0.44, -0.31, 1.40), (0.07, 0.56, 0.40), rot_euler=(0.0, -0.16, 0.0))
    mb.box("CabGlass", (0.44, 0.31, 1.40), (0.07, 0.56, 0.40), rot_euler=(0.0, -0.16, 0.0))
    # Rear spare tyre & jerrycan
    mb.cyl_axis("RubberTyre", (-1.56, 0.24, 0.86), (-1.72, 0.24, 0.86), 0.34, 0.34, segs=14)
    mb.cyl_axis("AlliedOliveDark", (-1.55, 0.24, 0.86), (-1.73, 0.24, 0.86), 0.18, 0.18, segs=10)
    mb.box("AlliedOliveDark", (-1.62, -0.36, 0.86), (0.18, 0.34, 0.46))
    mb.finalize(smooth_mats={"RubberTyre", "LampGlass"})


# ---------------------------------------------------------------------------
# 9. RAF Bedford QL Refueller Bowser (6.10 m)
# ---------------------------------------------------------------------------
def build_bedford_bowser() -> None:
    mb = MeshBuilder()
    mb.wheel_pair(1.94, 0.88, 0.50, 0.28, rim_mat="AlliedOliveDark")
    mb.wheel_pair(-1.58, 0.88, 0.50, 0.28, rim_mat="AlliedOliveDark")
    mb.box("ChassisBlack", (0.0, 0.0, 0.72), (5.84, 1.12, 0.24))
    mb.box("ChassisBlack", (3.00, 0.0, 0.68), (0.14, 2.04, 0.18))
    # Iconic blunt forward-control cab-over Bedford QL cab
    cab_xz = [
        (1.16, 0.82), (2.94, 0.82), (3.02, 1.66), (2.78, 2.40),
        (1.30, 2.46), (1.16, 2.34),
    ]
    mb.prism_xz("AlliedOlive", -0.96, 0.96, cab_xz)
    mb.box("IronDark", (3.01, 0.0, 1.24), (0.06, 1.38, 0.54))
    mb.box("CabGlass", (2.88, 0.0, 2.02), (0.08, 1.68, 0.52), rot_euler=(0.0, -0.28, 0.0))
    for side in (-1.0, 1.0):
        mb.box("CabGlass", (2.06, side * 0.97, 2.02), (0.96, 0.05, 0.46))
        mb.box("AlliedOliveDark", (-1.58, side * 0.96, 1.12), (1.28, 0.44, 0.08))
    # Aviation fuel tank body + RAF blue-grey band + domes + side hose booms + rear cabinet
    mb.box("AlliedOliveDark", (-0.82, 0.0, 1.00), (3.54, 1.98, 0.24))
    mb.oval_tank_x("AlliedOlive", -2.38, 0.88, y_rad=0.94, z_rad=0.70, z_center=1.78, segs=22)
    for sx in (-1.92, -0.78, 0.36):
        mb.oval_tank_x("RafBlueGrey", sx - 0.06, sx + 0.06, y_rad=0.97, z_rad=0.73, z_center=1.78, segs=18)
        mb.cyl_axis("AlliedOliveDark", (sx, 0.0, 2.44), (sx, 0.0, 2.58), 0.22, segs=12)
    for side in (-1.0, 1.0):
        mb.cyl_axis("IronDark", (-2.42, side * 0.98, 1.24), (0.92, side * 0.98, 1.24), 0.10, segs=10)
    mb.box("AlliedOliveDark", (-2.72, 0.0, 1.54), (0.64, 1.76, 1.02), bevel=0.03)
    mb.finalize(smooth_mats={"RubberTyre", "AlliedOlive", "IronDark"})


# ---------------------------------------------------------------------------
# 10. US M3 Armored Half-Track (6.17 m)
# ---------------------------------------------------------------------------
def build_m3_halftrack() -> None:
    mb = MeshBuilder()
    mb.wheel_pair(2.04, 0.82, 0.44, 0.24, rim_mat="AlliedOliveDark")
    for side in (-1.0, 1.0):
        mb.track_run(-2.46, 0.56, side * 0.82, width=0.34, height=0.84, n_wheels=4, wheel_r=0.28, rim_mat="AlliedOliveDark")
    mb.box("ChassisBlack", (-0.12, 0.0, 0.48), (5.56, 1.28, 0.24))
    # Signature front unditching roller drum!
    mb.cyl_axis("IronDark", (2.96, -0.76, 0.68), (2.96, 0.76, 0.68), 0.16, segs=12)
    # Armored engine hood & louvered grille
    mb.box("AlliedOlive", (2.06, 0.0, 1.16), (1.62, 1.18, 0.82), bevel=0.03)
    mb.box("AlliedOliveDark", (2.88, 0.0, 1.14), (0.06, 1.04, 0.68))
    # Open armored cab & rear personnel compartment
    mb.box("AlliedOlive", (-0.72, 0.0, 1.30), (4.16, 1.92, 0.96), bevel=0.03)
    mb.box("InteriorDark", (-0.98, 0.0, 1.62), (3.44, 1.66, 0.36))
    for side in (-1.0, 1.0):
        mb.box("AlliedCanvas", (-1.12, side * 0.66, 1.48), (2.96, 0.32, 0.18))
        mb.box("AlliedOliveDark", (-0.94, side * 0.92, 0.98), (3.18, 0.34, 0.10))
        mb.prism_xz("AlliedOlive", side * 0.82 - 0.20, side * 0.82 + 0.20, [
            (1.34, 0.62), (1.68, 1.02), (2.34, 1.04), (2.68, 0.84), (2.58, 0.76),
            (2.26, 0.96), (1.74, 0.94), (1.44, 0.58),
        ])
    # Armored windshield visor + pintle .50 cal MG
    mb.box("AlliedOliveDark", (1.26, 0.0, 1.94), (0.10, 1.80, 0.44), rot_euler=(0.0, -0.14, 0.0))
    mb.box("CabGlass", (1.29, -0.44, 1.94), (0.06, 0.58, 0.24), rot_euler=(0.0, -0.14, 0.0))
    mb.box("CabGlass", (1.29, 0.44, 1.94), (0.06, 0.58, 0.24), rot_euler=(0.0, -0.14, 0.0))
    mb.cyl_axis("Gunmetal", (0.56, 0.0, 1.72), (0.56, 0.0, 2.24), 0.04, segs=8)
    mb.cyl_axis("Gunmetal", (0.34, 0.0, 2.24), (1.42, 0.0, 2.28), 0.036, 0.026, segs=8)
    mb.finalize(smooth_mats={"RubberTyre", "Gunmetal", "IronDark"})


# ---------------------------------------------------------------------------
# 11. US M4A3 Sherman Medium Tank (hull 5.91 m, total ~6.45 m w/ 75 mm gun)
# ---------------------------------------------------------------------------
def build_sherman_m4() -> None:
    mb = MeshBuilder()
    for side in (-1.0, 1.0):
        mb.track_run(-2.72, 2.66, side * 1.06, width=0.44, height=1.06, n_wheels=6, wheel_r=0.28, rim_mat="AlliedOliveDark")
    # Tall Sherman hull with iconic sloped front glacis & rounded transmission nose
    hull_xz = [
        (-2.88, 0.86), (-2.64, 0.62), (2.44, 0.62), (2.92, 0.96),
        (2.86, 1.16), (1.76, 1.88), (-2.62, 1.88), (-2.90, 1.56),
    ]
    mb.prism_xz("AlliedOlive", -1.24, 1.24, hull_xz)
    # Rear engine deck grating + side stowage
    mb.box("IronDark", (-1.80, 0.0, 1.90), (1.30, 1.76, 0.06))
    for side in (-1.0, 1.0):
        mb.box("AlliedOliveDark", (-0.04, side * 1.26, 1.12), (5.56, 0.22, 0.10))
    # Rounded cast Sherman turret (12-sided cylindrical loft) + cupola + 75 mm M3 gun
    mb.cyl_axis("AlliedOlive", (0.14, 0.0, 1.86), (0.10, 0.0, 2.58), 0.96, 0.88, segs=14)
    mb.box("AlliedOlive", (-0.64, 0.0, 2.24), (0.72, 1.24, 0.64), bevel=0.10)
    mb.cyl_axis("AlliedOliveDark", (-0.28, 0.24, 2.56), (-0.28, 0.24, 2.78), 0.32, 0.30, segs=12)
    # Wide cast gun rotor shield + 75 mm barrel
    mb.box("AlliedOliveDark", (1.08, 0.0, 2.24), (0.34, 0.92, 0.44), bevel=0.06)
    mb.cyl_axis("Gunmetal", (1.18, 0.0, 2.25), (3.44, 0.0, 2.25), 0.078, 0.058, segs=12)
    mb.finalize(smooth_mats={"AlliedOlive", "Gunmetal", "RubberTyre"})


# ---------------------------------------------------------------------------
# 12. Panzerkampfwagen VI Tiger I Heavy Tank (hull 6.32 m, total ~7.85 m)
# ---------------------------------------------------------------------------
def build_tiger_i() -> None:
    mb = MeshBuilder()
    # Wide 725 mm Tiger I tracks!
    for side in (-1.0, 1.0):
        mb.track_run(-2.96, 2.94, side * 1.40, width=0.72, height=1.12, n_wheels=8, wheel_r=0.38, rim_mat="DunkelgelbDark")
    # Massive flat boxy Tiger I armored hull with overhanging side sponsons
    mb.box("DunkelgelbDark", (0.0, 0.0, 0.78), (5.84, 2.10, 0.74))
    hull_xz = [
        (-3.14, 0.96), (2.78, 0.96), (3.14, 1.24), (3.08, 1.44),
        (2.26, 1.48), (2.18, 1.88), (-3.12, 1.88), (-3.16, 1.46),
    ]
    mb.prism_xz("Dunkelgelb", -1.72, 1.72, hull_xz)
    # Camo patches + twin vertical rear exhaust shrouds
    for side in (-1.0, 1.0):
        mb.box("CamoGreen", (-0.65, side * 1.74, 1.46), (1.85, 0.05, 0.56))
        mb.box("CamoBrown", (1.10, side * 1.74, 1.46), (1.25, 0.05, 0.56))
        mb.cyl_axis("IronDark", (-3.22, side * 0.58, 1.08), (-3.22, side * 0.58, 1.88), 0.16, segs=10)
    mb.box("IronDark", (-1.92, 0.0, 1.90), (1.68, 2.38, 0.06))
    # Horseshoe-shaped Tiger I turret + rear bustle stowage bin + offset cupola
    mb.cyl_axis("Dunkelgelb", (-0.08, 0.0, 1.88), (-0.08, 0.0, 2.74), 1.24, 1.20, segs=16)
    mb.box("Dunkelgelb", (0.58, 0.0, 2.31), (1.18, 2.16, 0.84), bevel=0.06)
    mb.box("DunkelgelbDark", (-1.36, 0.0, 2.36), (0.56, 1.54, 0.64), bevel=0.04)
    mb.cyl_axis("DunkelgelbDark", (-0.36, 0.54, 2.72), (-0.36, 0.54, 3.04), 0.36, 0.34, segs=12)
    # Wide stepped Tiger I mantlet + long 88 mm KwK 36 L/56 + bulky muzzle brake
    mb.box("DunkelgelbDark", (1.24, 0.0, 2.32), (0.42, 1.46, 0.54), bevel=0.05)
    mb.cyl_axis("Gunmetal", (1.38, 0.0, 2.34), (4.54, 0.0, 2.34), 0.095, 0.068, segs=12)
    mb.cyl_axis("IronDark", (4.42, 0.0, 2.34), (4.74, 0.0, 2.34), 0.145, 0.145, segs=12)
    mb.finalize(smooth_mats={"Gunmetal", "IronDark", "RubberTyre"})


BUILDERS = {
    "kubelwagen-82": build_kubelwagen_82,
    "opel-blitz-tanker": build_opel_blitz_tanker,
    "sdkfz-251": build_sdkfz_251,
    "sdkfz-7": build_sdkfz_7,
    "panzer-iv-h": build_panzer_iv_h,
    "wirbelwind": build_wirbelwind,
    "civ-sedan-1939": build_civ_sedan_1939,
    "willys-mb": build_willys_mb,
    "bedford-bowser": build_bedford_bowser,
    "m3-halftrack": build_m3_halftrack,
    "sherman-m4": build_sherman_m4,
    "tiger-i": build_tiger_i,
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


def export_and_verify(slug: str, out_glb: Path) -> dict:
    target_len, min_tris, max_tris, max_bytes = BUDGETS[slug]
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    mn, mx = scene_bounds(meshes)
    # Seat wheel/track bottom strictly at Z = 0.0, centred on Y = 0.0.
    shift = Matrix.Translation((0.0, -0.5 * (mn.y + mx.y), -mn.z))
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
    tris = sum(
        acc[pr["indices"]]["count"] // 3
        for m in gltf.get("meshes", [])
        for pr in m.get("primitives", [])
        if pr.get("mode", 4) == 4
    )
    pos_accs = [
        acc[pr["attributes"]["POSITION"]]
        for m in gltf.get("meshes", [])
        for pr in m.get("primitives", [])
    ]
    gmin = [round(min(a["min"][i] for a in pos_accs), 3) for i in range(3)]
    gmax = [round(max(a["max"][i] for a in pos_accs), 3) for i in range(3)]
    print(
        f"[{slug}] {tris:,} tris, {n_bytes:,} bytes, imgs={n_imgs}, tex={n_tex}, "
        f"lenX={sz.x:.2f}m (ref {target_len:.2f}m), widY={sz.y:.2f}m, hZ={sz.z:.2f}m, "
        f"glTF_min={gmin}, glTF_max={gmax}"
    )
    assert n_imgs == 0 and n_tex == 0, f"{slug}: texture leak!"
    assert n_bytes <= max_bytes, f"{slug}: {n_bytes} > {max_bytes}"
    assert abs(gmin[1]) <= 0.005, f"{slug}: ground Y={gmin[1]} != 0"
    assert abs(sz.x - target_len) <= 0.45, f"{slug}: length {sz.x:.2f} != {target_len:.2f}"
    assert min_tris <= tris <= max_tris, f"{slug}: tris {tris} outside [{min_tris}, {max_tris}]"
    return {
        "slug": slug,
        "tris": tris,
        "bytes": n_bytes,
        "images": n_imgs,
        "gltf_min": gmin,
        "gltf_max": gmax,
        "size_xyz": [round(sz.x, 2), round(sz.y, 2), round(sz.z, 2)],
    }


def render_sanity(slug: str, render_dir: Path) -> None:
    render_dir.mkdir(parents=True, exist_ok=True)
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    mn, mx = scene_bounds(meshes)
    sz = mx - mn
    ctr = (mn + mx) * 0.5
    md = max(sz.x, sz.y, sz.z)

    bm = bmesh.new()
    bmesh.ops.create_cube(
        bm, size=1.0,
        matrix=Matrix.Translation((0.0, 0.0, -0.04)) @ Matrix.Diagonal((md * 1.6, md * 1.2, 0.08, 1.0)),
    )
    gm = bpy.data.meshes.new("_RoadRef")
    bm.to_mesh(gm)
    bm.free()
    gmat = bpy.data.materials.new("_RoadRefMat")
    gmat.use_nodes = True
    gmat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.30, 0.29, 0.26, 1.0)
    gmat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.92
    gm.materials.append(gmat)
    bpy.context.scene.collection.objects.link(bpy.data.objects.new("_RoadRef", gm))

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 16
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 2
    scene.render.resolution_x = 600
    scene.render.resolution_y = 360
    scene.render.image_settings.file_format = "PNG"
    scene.world = bpy.data.worlds.new("W")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.76, 0.82, 0.89, 1.0)
    bg.inputs["Strength"].default_value = 1.15
    ld = bpy.data.lights.new("Sun", type="SUN")
    ld.energy = 3.2
    lo = bpy.data.objects.new("Sun", ld)
    lo.rotation_euler = (0.62, 0.25, -0.72)
    scene.collection.objects.link(lo)
    cd = bpy.data.cameras.new("Cam")
    cd.type = "ORTHO"
    cd.clip_start, cd.clip_end = 0.1, md * 8.0
    co = bpy.data.objects.new("Cam", cd)
    scene.collection.objects.link(co)
    scene.camera = co
    dist = md * 2.2
    co.location = ctr + Vector((dist * 0.68, -dist * 0.62, dist * 0.38))
    cd.ortho_scale = md * 1.12
    co.rotation_euler = (ctr - co.location).normalized().to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = str(render_dir / f"{slug}_34.png")
    bpy.ops.render.render(write_still=True)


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
