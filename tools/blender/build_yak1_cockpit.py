"""Build the Yakovlev Yak-1 (`yak1`) hero 3D cockpit GLB (Spec 0150, Protected ADR-0015).

Fitted directly to ``yak1_lod0.glb`` exterior BVHs and synchronized 1:1 with the shared early
Yak-1 razorback canopy contract (``yak1_canopy_shape.py``). Modularized across:
- ``yak1_cockpit_atlas.py``    (2048x2048 Cyrillic VVS metric dials/stencils & clean PBR maps)
- ``yak1_cockpit_panel.py``    (3x3 panel, curved cord-wrapped arch, leather pad, olive PBP-1)
- ``yak1_cockpit_consoles.py`` (non-swapped port/stbd open-truss sidewall controls)
- ``build_yak1_cockpit.py``    (watertight A-14 tub/turtledeck, smooth sills, arched canopy,
                                perforated pedals, oval spade stick, quilted armour seat)

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python-exit-code 1 --python tools/blender/build_yak1_cockpit.py
"""

from __future__ import annotations

import argparse
import math
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from yak1_cockpit_atlas import (  # noqa: E402
    ATLAS_CELL,
    ATLAS_COLS,
    ATLAS_SIZE,
    ATLAS_SLOTS,
    YAK1_PLACARDS,
    generate_surface_maps,
    generate_yak1_atlas,
)

_GEN_MAPS_MODE = "--gen-maps-dir" in sys.argv
if not _GEN_MAPS_MODE:
    import bpy
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    from aircraft_common import (  # noqa: E402
        box,
        cylinder,
        cylinder_between,
        export_glb,
        image_material,
        join_cockpit_meshes,
        join_meshes,
        material,
        mesh_object,
        new_collection,
        reset_scene,
        tube_from_points,
    )
    from build_spitfire_cockpit import bake_contact_ao  # noqa: E402
    from cockpit_card_audit import (  # noqa: E402
        CardRegistry,
        audit_cards,
        create_card,
        pilot_eye_blender,
        placard_uv_corners,
        set_card_uvs,
        unregistered_atlas_objects,
    )
    from yak1_canopy_shape import (  # noqa: E402
        CANOPY_ARMOUR_BOT_X,
        CANOPY_ARMOUR_BOT_Z,
        CANOPY_ARMOUR_TOP_Z,
        CANOPY_BROW_BOW_U,
        CANOPY_HOOD_MID_Y,
        CANOPY_HOOD_REAR_Y,
        CANOPY_REAR_END_Y,
        CANOPY_WS_ARMOUR_TOP_Y,
        CANOPY_WS_BOW_Y,
        CANOPY_WS_FOOT_Y,
        REAR_WINDOW,
        armour_arch_outline,
        brow_pane,
        canopy_arch_point,
        canopy_arch_points,
        canopy_crown_z,
        canopy_half_width,
        canopy_sill_z,
        quarter_pane,
        rear_surface,
    )
    from yak1_cockpit_consoles import build_sidewall_controls  # noqa: E402
    from yak1_cockpit_panel import PANEL_XZ, PANEL_Y, build_panel_and_sight  # noqa: E402

CARD_AUDIT_ID = "yak1"
EYE_BLENDER = (0.000, -0.520, 0.720)
SEAT_ARMOUR_Y = -0.800
ARMOUR_XZ = [
    (-.200, .200), (.200, .200), (.208, .480),
    (.148, .555), (.106, .680), (.072, .716), (0.000, .726),
    (-.072, .716), (-.106, .680), (-.148, .555), (-.208, .480),
]


# ---------------------------------------------------------------------------
# Exterior LOD0 BVH Extraction
# ---------------------------------------------------------------------------


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import yak1_lod0.glb once to extract canopy and hull BVHs."""
    reset_scene()
    res = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in res:
        raise RuntimeError(f"Could not import {exterior_path}: {res}")

    required = ("Canopy", "CanopyHoodGlass", "RearCanopyGlass", "FuselageFront", "FuselageCenter", "FuselageRear")
    for name in required:
        if bpy.data.objects.get(name) is None:
            raise RuntimeError(f"Exterior {exterior_path} missing {name}")

    def make_bvh(names: tuple[str, ...]) -> BVHTree:
        verts, tris, off = [], [], 0
        for n in names:
            obj = bpy.data.objects.get(n)
            if obj is None or obj.type != "MESH":
                continue
            obj.data.calc_loop_triangles()
            mw = obj.matrix_world
            verts.extend(mw @ v.co for v in obj.data.vertices)
            tris.extend(
                (t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off)
                for t in obj.data.loop_triangles
            )
            off += len(obj.data.vertices)
        return BVHTree.FromPolygons(verts, tris, all_triangles=True)

    return {
        "canopy_bvh": make_bvh(("Canopy", "CanopyHoodGlass", "RearCanopyGlass")),
        "fuselage_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear")),
        "hull_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear", "Canopy", "CanopyHoodGlass", "RearCanopyGlass")),
    }


def fuselage_outer_x(y: float, z: float, fuse_bvh: BVHTree) -> float:
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((1.2, y, z)), Vector((-1.0, 0.0, 0.0)), 1.5)
    if hit is not None:
        return abs(hit.x)
    loc, _, _, _ = fuse_bvh.find_nearest(Vector((0.35, y, z)))
    return abs(loc.x) if loc is not None else 0.34


def fuselage_top_z(x: float, y: float, fuse_bvh: BVHTree) -> float | None:
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((x, y, 1.5)), Vector((0.0, 0.0, -1.0)), 1.5)
    return float(hit.z) if hit is not None else None


# ---------------------------------------------------------------------------
# Yak-1 Showcase Cockpit Builder Context
# ---------------------------------------------------------------------------


class Yak1ShowcaseCockpit:
    def __init__(self, atlas_path: str, surface_maps: dict[str, tuple[str, str, str]]):
        reset_scene()
        self.group = new_collection("HeroCockpit")
        self.live: list[bpy.types.Object] = []
        self.covers: list[bpy.types.Object] = []
        self.atlas_objects: set[bpy.types.Object] = set()
        self.animated_specs: list[tuple[str, list[bpy.types.Object], tuple[float, float, float], str | None]] = []
        self.cards = CardRegistry()
        self.slots = ATLAS_SLOTS

        def _im(name: str, key: str, uv_scale: float):
            alb, nrm, orm = surface_maps[key]
            return image_material(name, alb, nrm, uv_scale=uv_scale, orm_path=orm)

        self.mat = {
            "panel_face": _im("Yak1CockpitPanelFace", "crinkle", 4.2),
            "panel": _im("Yak1PanelCrackle", "crinkle", 4.2),
            "paint": _im("Yak1A14Paint", "a14", 2.2),
            "tubular": _im("Yak1A14Tubular", "tubular", 2.8),
            "frame": _im("Yak1CanopyFrame", "frame", 2.6),
            "canopy": _im("Yak1CanopyFramePaint", "a14", 2.4),
            "wall": _im("Yak1InteriorWall", "wall", 2.0),
            "olive": _im("Yak1OliveKhaki", "olive", 3.0),
            "leather": _im("Yak1Leather", "leather", 4.0),
            "cord": _im("Yak1GripCord", "cord", 7.5),
            "wood": _im("Yak1BirchWood", "wood", 5.5),
            "rubber": _im("Yak1MatteRubber", "rubber", 4.0),
            "black": material("Yak1Bakelite", (.022, .023, .025), .40, .03),
            "bakelite_brown": material("Yak1BakeliteBrown", (.072, .036, .022), .44, .03),
            "steel": material("Yak1Steel", (.26, .28, .30), .36, .80),
            "alloy": material("Yak1Alloy", (.48, .50, .52), .32, .84),
            "brass": material("Yak1Brass", (.40, .28, .10), .36, .80),
            "red": material("Yak1Red", (.46, .042, .026), .42, .05),
            "yellow": material("Yak1Yellow", (.68, .46, .040), .46, .02),
            "green": material("Yak1Green", (.08, .28, .12), .46, .04),
            "blue": material("Yak1OxygenSlate", (.11, .21, .31), .48, .08),
            "armour_edge": material("Yak1ArmourEdge", (.08, .28, .19), .12, .0, alpha=.56, double_sided=True),
            "refl_edge": material("Yak1ReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "webbing": material("Yak1Webbing", (.25, .22, .14), .88, .0, double_sided=True),
            "ink": material("Yak1Needle", (.84, .88, .72), .52, .04),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("Yak1DialAtlas", atlas_path, roughness=.66, metallic=.04),
        }
        # Material aliases keep surface count <= 80 budget without losing visual fidelity
        self.mat["blind"] = self.mat["panel"]
        self.mat["zinc"] = self.mat["steel"]
        self.mat["copper"] = self.mat["brass"]
        for key, mat in self.mat.items():
            if key in {"glass", "armour_edge", "refl_edge", "dial", "blind", "zinc", "copper"}:
                continue
            self._wire_vertex_ao(mat)

    @staticmethod
    def _wire_vertex_ao(mat: bpy.types.Material) -> None:
        if not mat.use_nodes:
            return
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        bsdf = nodes.get("Principled BSDF")
        if bsdf is None:
            return
        vcol = nodes.new("ShaderNodeVertexColor")
        vcol.layer_name = "Color"
        mix = nodes.new("ShaderNodeMix")
        mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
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

    def mesh(self, name: str, verts, faces, mat_key: str, smooth: bool = False, split_deg: float = 36.0):
        return mesh_object(name, verts, faces, self.group, self.mat[mat_key], smooth=smooth, split_angle_deg=split_deg)

    def card(self, name: str, verts, faces, mat_key: str, facing: str = "eye", kind: str | None = None):
        obj = create_card(self.group, name, verts, faces, self.mat[mat_key])
        if kind is None:
            kind = ("needle" if name.startswith("Needle")
                    else "rotor" if name in {"DirectionCard", "CompassCard"} else "card")
        self.cards.add(obj, facing, kind)
        return obj

    def placard_uv_map(self, slot_key: str):
        spec = YAK1_PLACARDS.get(slot_key)
        return placard_uv_corners(spec[2]) if spec is not None else ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))

    def audit_cards(self) -> None:
        stray = unregistered_atlas_objects(self.group, self.cards, [self.mat["dial"]])
        if stray:
            raise RuntimeError("atlas cards built outside card(): " + ", ".join(o.name for o in stray))
        audit_cards(self.cards, pilot_eye_blender(CARD_AUDIT_ID), CARD_AUDIT_ID)

    @staticmethod
    def bevel(obj, width: float, segments: int = 2):
        if width > 0:
            mod = obj.modifiers.new("Machined edges", "BEVEL")
            mod.width, mod.segments = width, segments
        return obj

    def box(self, name: str, xyz, size, mat_key: str, edge: float = .0025, rotation=(0, 0, 0), smooth: bool = False):
        obj = self.bevel(box(name, xyz, size, self.group, self.mat[mat_key], rotation), edge)
        if smooth:
            for p in obj.data.polygons:
                p.use_smooth = True
        return obj

    def tube(self, name: str, points, radius: float, mat_key: str, resolution: int = 2):
        return tube_from_points(name, points, radius, self.group, self.mat[mat_key], resolution)

    def rod(self, name: str, start, end, r: float, mat_key: str, n: int = 16):
        return cylinder_between(name, start, end, r, self.group, self.mat[mat_key], vertices=n)

    def disk(self, name: str, xyz, r: float, depth: float, mat_key: str, n: int = 24, axis=(0, 1, 0)):
        return cylinder(name, xyz, r, depth, self.group, self.mat[mat_key], axis=axis, vertices=n)

    def plate(self, name: str, xz, y: float, depth: float, mat_key: str, edge: float = .0025):
        n = len(xz)
        faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
        faces += [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
        return self.bevel(
            self.mesh(name, [(x, y + off, z) for off in (0, depth) for x, z in xz], faces, mat_key),
            edge,
        )

    def slab(self, name: str, outline, thickness, mat_key: str):
        n = len(outline)
        faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
        faces += [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
        verts = [tuple(p) for p in outline] + [tuple(p + thickness) for p in outline]
        return self.mesh(name, verts, faces, mat_key)

    def strip(self, name: str, a, b, width: float, depth: float, mat_key: str):
        a_v, b_v = Vector(a), Vector(b)
        obj = self.box(name, (a_v + b_v) / 2, (width, (b_v - a_v).length, depth), mat_key, min(width, depth) * .22)
        obj.rotation_mode = "QUATERNION"
        obj.rotation_quaternion = (b_v - a_v).to_track_quat("Y", "Z")
        return obj

    def mitred_bar(self, name: str, points, section, inward_fn, mat_key: str,
                   closed: bool = False, outward_from: Vector | None = None):
        pts = [Vector(p) for p in points]
        n_pts, n_sec = len(pts), len(section)
        segs = []
        for i in range(n_pts if closed else n_pts - 1):
            a, b = pts[i], pts[(i + 1) % n_pts]
            d = (b - a).normalized()
            n = Vector(inward_fn(d))
            n = (n - d * n.dot(d)).normalized()
            w = d.cross(n)
            if outward_from is not None and w.dot((a + b) * 0.5 - outward_from) < 0.0:
                w = -w
            segs.append((d, n, w))
        verts = []
        for i, p in enumerate(pts):
            near = (segs[i - 1], segs[i]) if closed else (segs[max(0, i - 1)], segs[min(i, n_pts - 2)])
            mitre = (near[0][0] + near[1][0]).normalized()
            for u, v in section:
                corner = Vector()
                for d, n, w in near:
                    q = w * u + n * v
                    denom = d.dot(mitre)
                    corner += p + q - d * (q.dot(mitre) / (denom if abs(denom) > 1e-4 else 1.0))
                verts.append(tuple(corner * 0.5))
        faces = [
            (i * n_sec + j, i * n_sec + (j + 1) % n_sec,
             ((i + 1) % n_pts) * n_sec + (j + 1) % n_sec, ((i + 1) % n_pts) * n_sec + j)
            for i in range(len(segs)) for j in range(n_sec)
        ]
        if not closed:
            faces.append(tuple(range(n_sec - 1, -1, -1)))
            faces.append(tuple((n_pts - 1) * n_sec + j for j in range(n_sec)))
        return self.mesh(name, verts, faces, mat_key, smooth=True, split_deg=28.0)

    def screw(self, p, r: float = .0026, axis=(0, -1, 0), mat_key: str = "zinc"):
        self.disk("Screw head", p, r, .0018, mat_key, 8, axis)

    def skin(self, name: str, rings, mat_key: str, thickness: float = 0.0, smooth: bool = True):
        n = len(rings[0])
        obj = self.mesh(
            name,
            [v for ring in rings for v in ring],
            [(i * n + j, i * n + j + 1, (i + 1) * n + j + 1, (i + 1) * n + j)
             for i in range(len(rings) - 1) for j in range(n - 1)],
            mat_key,
            smooth,
        )
        if thickness:
            mod = obj.modifiers.new("Skin gauge", "SOLIDIFY")
            mod.thickness, mod.offset = thickness, 0
        return obj

    @staticmethod
    def circle(r: float, y: float = 0.0, segments: int = 32):
        return [(r * math.cos(math.tau * i / segments), y, r * math.sin(math.tau * i / segments))
                for i in range(segments)]

    def uv(self, name: str, u: float, v: float):
        i = self.slots[name]
        return (
            ((i % ATLAS_COLS) * ATLAS_CELL + 2 + (ATLAS_CELL - 4) * u) / ATLAS_SIZE,
            1.0 - ((i // ATLAS_COLS) * ATLAS_CELL + 2 + (ATLAS_CELL - 4) * (1.0 - v)) / ATLAS_SIZE,
        )

    def badge(self, name: str, corners, key: str | None = None):
        slot_key = key or name
        obj = self.card(name, corners, [(0, 1, 2, 3)], "dial", kind="card")
        corner_uvs = self.placard_uv_map(slot_key)
        set_card_uvs(obj, lambda vi: self.uv(slot_key, *corner_uvs[vi]))
        self.atlas_objects.add(obj)
        return obj

    def placard_front(self, key: str, x: float, y: float, z: float, w: float, h: float, tilt_deg: float = 0.0):
        self.box(f"{key} backing", (x, y + .0020, z), (w + .003, .0030, h + .003), "frame", .0006,
                 rotation=(math.radians(tilt_deg), 0, 0))
        ct, st = math.cos(math.radians(tilt_deg)), math.sin(math.radians(tilt_deg))
        hw, hh = w * 0.5, h * 0.5
        pts = [
            (x - hw, y + hh * st, z - hh * ct), (x + hw, y + hh * st, z - hh * ct),
            (x + hw, y - hh * st, z + hh * ct), (x - hw, y - hh * st, z + hh * ct),
        ]
        return self.badge(f"{key} label", pts, key=key)

    def placard_side(self, key: str, x: float, y: float, z: float, len_y: float, h_z: float, normal_x: float = 1.0):
        nx = 1.0 if normal_x >= 0 else -1.0
        self.box(f"{key} plate", (x - nx * .0020, y, z), (.0032, len_y + .003, h_z + .003), "frame", .0006)
        hy, hz = len_y * 0.5, h_z * 0.5
        if nx > 0:
            pts = [(x, y - hy, z - hz), (x, y + hy, z - hz), (x, y + hy, z + hz), (x, y - hy, z + hz)]
        else:
            pts = [(x, y + hy, z - hz), (x, y - hy, z - hz), (x, y - hy, z + hz), (x, y + hy, z + hz)]
        return self.badge(f"{key} label", pts, key=key)

    def pane(self, name: str, corners):
        obj = self.card(name, corners, [tuple(range(len(corners)))], "glass", facing="any", kind="pane")
        uv = obj.data.uv_layers.new(name="UVMap").data
        if len(corners) == 4:
            corner_uvs = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
        else:
            xs, zs = [p[0] for p in corners], [p[2] for p in corners]
            corner_uvs = [((x - min(xs)) / max(1e-5, max(xs) - min(xs)),
                           (z - min(zs)) / max(1e-5, max(zs) - min(zs)))
                          for x, z in zip(xs, zs)]
        for loop in obj.data.loops:
            uv[loop.index].uv = corner_uvs[loop.vertex_index]
        self.live.append(obj)
        return obj

    def face(self, name: str, xyz, r: float, tile: str | None = None):
        verts = self.circle(r)
        obj = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "panel")
        obj.location = xyz
        uv = obj.data.uv_layers.new(name="UVMap").data
        for loop in obj.data.loops:
            vx, _, vz = verts[loop.vertex_index]
            u, v = .5 + .5 * vx / r, .5 + .5 * vz / r
            uv[loop.index].uv = self.uv(tile, u, v) if tile else (u, v)
        if tile:
            self.atlas_objects.add(obj)
        return obj

    def face_oriented(self, name: str, ctr, r: float, normal_vec, up_vec, tile: str | None = None):
        n = Vector(normal_vec).normalized()
        up = Vector(up_vec)
        up = (up - n * up.dot(n)).normalized()
        right = up.cross(n).normalized()
        if right.cross(up).dot(n) < 0:
            right = -right
        c_v = Vector(ctr)
        segs = 32
        verts = [
            tuple(c_v + (right * math.cos(math.tau * i / segs) + up * math.sin(math.tau * i / segs)) * r)
            for i in range(segs)
        ]
        obj = self.card(name, verts, [tuple(range(segs))], "dial" if tile else "glass")
        uv = obj.data.uv_layers.new(name="UVMap").data
        for loop in obj.data.loops:
            a = math.tau * loop.vertex_index / segs
            u, v = .5 + .5 * math.cos(a), .5 + .5 * math.sin(a)
            uv[loop.index].uv = self.uv(tile, u, v) if tile else (u, v)
        if tile:
            self.atlas_objects.add(obj)
        return obj

    def needle(self, name: str, xyz, r: float, width: float = .0014):
        outline = [(-width, -.22 * r), (width, -.22 * r), (width, .54 * r),
                   (0, .93 * r), (-width, .54 * r)]
        obj = self.card(name, [(x, 0, z) for x, z in outline], [tuple(range(len(outline)))], "ink")
        obj.location = xyz
        self.live.append(obj)
        return obj

    def knob_sculpted(self, name: str, cx: float, cy: float, cz: float, rx: float, ry: float, rz: float, mat_key: str):
        n_u, n_v = 16, 8
        verts = []
        for i in range(n_v):
            phi = -math.pi * 0.5 + math.pi * i / (n_v - 1)
            cp, sp = math.cos(phi), math.sin(phi)
            sy = math.copysign(abs(sp) ** 0.72, sp)
            cr = abs(cp) ** 0.72
            for j in range(n_u):
                th = math.tau * j / n_u
                verts.append((cx + rx * cr * math.cos(th), cy + ry * sy, cz + rz * cr * math.sin(th)))
        faces = [
            (i * n_u + j, i * n_u + (j + 1) % n_u, (i + 1) * n_u + (j + 1) % n_u, (i + 1) * n_u + j)
            for i in range(n_v - 1) for j in range(n_u)
        ]
        return self.mesh(name, verts, faces, mat_key, smooth=True)

    def instrument(self, name: str, x: float, y: float, z: float, r: float, action: str | None = None,
                   bezel_mat: str = "black"):
        profile = [
            (1.10, .004), (1.10, -.004), (1.06, -.0082), (1.03, -.0112),
            (.98, -.0122), (.92, -.0082), (.88, -.003),
        ]
        n = 32
        verts = [(x + vx, yy, z + vz) for rr, off in profile for vx, yy, vz in self.circle(rr * r, y + off, n)]
        obj = self.mesh(
            f"{name} bezel",
            verts,
            [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
             for i in range(len(profile) - 1) for j in range(n)],
            bezel_mat,
            True,
        )
        obj.data.materials.append(self.mat["steel"])
        for poly in list(obj.data.polygons)[2 * n:3 * n]:
            poly.material_index = 1
        self.face(f"{name} dial", (x, y - .004, z), .93 * r, name)
        self.covers.append(self.face(f"{name} glass", (x, y - .0130, z), .88 * r))
        for dx in (-.79, .79):
            for dz in (-.78, .78):
                self.screw((x + dx * r, y - .004, z + dz * r), .0017)
        if action == "card":
            self.live.append(self.face("DirectionCard", (x, y - .008, z), .77 * r, "Compass"))
            self.box("Lubber index", (x, y - .0108, z + r * .67), (.0020, .003, .008), "ink", .0004)
        elif action:
            self.needle("Needle" + name, (x, y - .0095, z), .88 * r)
            self.disk("Pointer boss", (x, y - .0110, z), .0028, .0020, "black", 14)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "Yak1DialAtlas"), -1)
        mw = obj.matrix_world
        for poly in mesh.polygons:
            if poly.material_index == dial_idx:
                continue
            n = poly.normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            for li in poly.loop_indices:
                v = mw @ mesh.vertices[mesh.loops[li].vertex_index].co
                if az >= ax and az >= ay:
                    uv_data[li].uv = (v.x, v.y)
                elif ax >= ay:
                    uv_data[li].uv = (v.y, v.z)
                else:
                    uv_data[li].uv = (v.x, v.z)

    def _bake_vertex_ao(self, obj: bpy.types.Object) -> None:
        data = obj.data
        uv2 = data.uv_layers.get("ContactAO")
        if uv2 is None:
            return
        dial_idx = next((i for i, m in enumerate(data.materials) if m and m.name == "Yak1DialAtlas"), -1)
        col_attr = data.color_attributes.get("Color")
        if col_attr is None:
            col_attr = data.color_attributes.new(name="Color", type="BYTE_COLOR", domain="CORNER")
        uv2_data = uv2.data
        rgba = [1.0] * (len(data.loops) * 4)
        for poly in data.polygons:
            is_dial = poly.material_index == dial_idx
            for li in poly.loop_indices:
                ao = 1.0 if is_dial else max(0.50, min(1.0, uv2_data[li].uv[0] * 1.08))
                base = li * 4
                rgba[base] = rgba[base + 1] = rgba[base + 2] = ao
                rgba[base + 3] = 1.0
        col_attr.data.foreach_set("color", rgba)

    def export(self, output: Path) -> None:
        self.audit_cards()
        for obj in self.covers:
            obj.data.materials[0] = self.mat["glass"]
        self.live.append(join_cockpit_meshes("GaugeGlazing", self.covers, self.group))
        for obj in list(self.group.objects):
            bpy.context.view_layer.objects.active = obj
            for mod in list(obj.modifiers):
                bpy.ops.object.modifier_apply(modifier=mod.name)
            if obj not in self.live:
                self._assign_cubic_uvs(obj)

        animated_nodes: dict[str, bpy.types.Object] = {}
        animated_pivots: dict[str, Vector] = {}
        for node_name, parts, pivot, parent_name in self.animated_specs:
            for pt in parts:
                bpy.context.view_layer.objects.active = pt
                for mod in list(pt.modifiers):
                    bpy.ops.object.modifier_apply(modifier=mod.name)
                pt.data.transform(pt.matrix_world)
                pt.matrix_world.identity()
                pt.data.update()
            pivot_vec = Vector(pivot)
            joined = join_cockpit_meshes(node_name, parts, self.group)
            joined.data.name = node_name
            for v in joined.data.vertices:
                v.co = v.co - pivot_vec
            joined.data.update()
            joined.matrix_world.identity()
            if parent_name is not None:
                joined.parent = animated_nodes[parent_name]
                joined.location = pivot_vec - animated_pivots[parent_name]
            else:
                joined.location = pivot_vec
            self._assign_cubic_uvs(joined)
            animated_nodes[node_name] = joined
            animated_pivots[node_name] = pivot_vec
            self.live.append(joined)

        structure = join_cockpit_meshes(
            "CockpitStructure",
            [o for o in self.group.objects if o not in self.live],
            self.group,
        )
        bpy.context.view_layer.objects.active = structure
        for mod in list(structure.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)
        bpy.context.view_layer.update()

        ao_targets = [structure, *animated_nodes.values()]
        bvh_verts, bvh_tris = [], []
        vert_offset = 0
        for ao_obj in ao_targets:
            ao_data = ao_obj.data
            ao_data.calc_loop_triangles()
            mw = ao_obj.matrix_world
            bvh_verts.extend(mw @ v.co for v in ao_data.vertices)
            bvh_tris.extend(tuple(idx + vert_offset for idx in t.vertices) for t in ao_data.loop_triangles)
            vert_offset += len(ao_data.vertices)
        combined_bvh = BVHTree.FromPolygons(bvh_verts, bvh_tris, all_triangles=True)
        for ao_obj in ao_targets:
            bake_contact_ao(ao_obj, combined_bvh)
            self._bake_vertex_ao(ao_obj)

        triangles = sum(len(o.data.loop_triangles) for o in self.group.objects)
        surfaces = sum(len(o.data.materials) for o in self.group.objects)
        print(f"[yak1-cockpit] {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Watertight Tub, Smooth Sills, Welded Truss, Quilted Armour Seat, Pedals & Stick
# ---------------------------------------------------------------------------


def build_tub_and_spaceframe(c: Yak1ShowcaseCockpit, ext: dict):
    """Build smooth watertight A-14 tub, fully sealed aft razorback bulkhead (CKP-01/09),
    crisp smooth sills (CKP-10), compact rounded cowl hood (CKP-11), open KhMA steel-tube
    truss, perforated leather-strapped pedals, quilted leather seat & oval spade stick (CKP-05/07).
    """
    fuse_bvh = ext["fuselage_bvh"]
    canopy_bvh = ext["canopy_bvh"]

    ys = [-1.245 + i * (0.310 - (-1.245)) / 36 for i in range(37)]

    def quarter_sill_x(y: float) -> float:
        y_c = max(CANOPY_REAR_END_Y, min(CANOPY_WS_FOOT_Y, y))
        if y_c >= CANOPY_WS_BOW_Y:
            th = max(0.0, min(1.0, (CANOPY_WS_FOOT_Y - y_c) / (CANOPY_WS_FOOT_Y - CANOPY_WS_BOW_Y)))
            return CANOPY_ARMOUR_BOT_X + (0.348 - CANOPY_ARMOUR_BOT_X) * (th ** 0.72)
        return canopy_half_width(y_c)

    # Pre-sample & low-pass smooth fuselage outer width to eliminate wavy donor mesh ripples (CKP-10)
    raw_hull_sill = [
        min(quarter_sill_x(y), fuselage_outer_x(y, min(0.49, canopy_sill_z(max(CANOPY_REAR_END_Y, min(CANOPY_WS_FOOT_Y, y))) - 0.004), fuse_bvh) - 0.008)
        for y in ys
    ]
    smooth_sill = list(raw_hull_sill)
    for _ in range(4):
        smooth_sill = [
            smooth_sill[0],
            *[min(raw_hull_sill[i], 0.25 * smooth_sill[i - 1] + 0.50 * smooth_sill[i] + 0.25 * smooth_sill[i + 1])
              for i in range(1, len(smooth_sill) - 1)],
            smooth_sill[-1],
        ]

    def smooth_sill_at(y: float) -> float:
        if y <= ys[0]:
            return smooth_sill[0]
        if y >= ys[-1]:
            return smooth_sill[-1]
        t = (y - ys[0]) / (ys[-1] - ys[0]) * (len(ys) - 1)
        i = min(int(t), len(ys) - 2)
        return smooth_sill[i] * (1.0 - (t - i)) + smooth_sill[i + 1] * (t - i)

    def tub_wall_x(y: float, z: float, inset: float = 0.036) -> float:
        ox = fuselage_outer_x(y, max(-0.08, min(0.49, z)), fuse_bvh)
        cw = smooth_sill_at(y)
        limit = ox - inset
        if z > 0.30:
            t_hi = min(1.0, (z - 0.30) / 0.20)
            limit = min(limit, cw - 0.012 * t_hi - 0.008)
        if y < -0.92:
            limit = min(limit, cw - 0.010)
        return min(0.352, max(0.14, limit))

    def tub_ring(y: float) -> list[tuple[float, float, float]]:
        z_top = canopy_sill_z(max(CANOPY_REAR_END_Y, min(CANOPY_WS_FOOT_Y, y))) - 0.012
        z_bot = -0.062
        zs = [-0.042, 0.065, 0.180, 0.295, 0.405, z_top]
        sb = [(0.0, y, z_bot)]
        for z in zs:
            ins = 0.040 if (y < -1.12 or y > 0.20) else (0.018 if z >= z_top - 0.005 else 0.034)
            sb.append((tub_wall_x(y, z, inset=ins), y, z))
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        return port + sb

    # 1. Smooth Matte A-14 Sidewall Liner (clean painted fabric/metal behind open truss, ZERO moire!)
    c.skin("Painted cockpit sidewall", [tub_ring(y) for y in ys], "wall", thickness=0.005, smooth=True)

    # 2. Forward Engine Firewall (y=+0.300) & FULL-ARCH Aft Razorback Turtledeck Bulkhead (CKP-01 + CKP-09)
    fwd_ring = tub_ring(0.300)
    c.plate("Forward engine firewall", [(p[0] * 0.996, min(p[2], 0.525)) for p in fwd_ring], 0.300, .016, "paint", .002)

    # Aft bulkhead spans BOTH lower fuselage tub AND full curved upper razorback arch up to z=0.785!
    aft_y = -1.234
    aft_tub = tub_ring(aft_y)
    aft_arch_raw = canopy_arch_points(aft_y, 25)  # port sill -> crown -> stbd sill
    aft_arch_in = [((p.x * 0.996), (p.z - 0.002)) for p in reversed(aft_arch_raw)]  # overlaps Rear roof crown (-0.005) while staying inside RearCanopyFrame!
    aft_poly = [(p[0] * 0.998, p[2]) for p in aft_tub] + aft_arch_in
    c.plate("Aft fuselage bulkhead", aft_poly, aft_y - 0.004, .016, "paint", .002)

    # 3. Razor-Straight Analytic A-14 Canopy Sill Coaming (ZERO donor-hull jog, R1-02/CKP-10)
    sill_ys = [-1.242 + i * (CANOPY_WS_FOOT_Y - 0.002 - (-1.242)) / 36.0 for i in range(37)]
    for side in (-1, 1):
        s_in, s_mid, s_out = [], [], []
        for sy in sill_ys:
            z_s = canopy_sill_z(max(CANOPY_REAR_END_Y, min(CANOPY_WS_FOOT_Y, sy)))
            x_q = quarter_sill_x(sy)
            x_out = min(x_q, smooth_sill_at(sy) + 0.003)
            x_in = min(x_out - 0.010, x_q - 0.036)
            x_mid = min(x_out - 0.002, x_in + 0.015)
            s_in.append((side * x_in, sy, z_s - 0.022))
            s_mid.append((side * x_mid, sy, z_s + 0.004))
            s_out.append((side * (x_out + 0.003), sy, z_s + 0.008))
        c.skin(
            "Cockpit sill coaming",
            [s_in, s_mid, s_out] if side > 0 else [s_out, s_mid, s_in],
            "paint", thickness=0.005, smooth=True,
        )

    # 4. Satin Riveted A-14 Floorboard, Floor Crossbeams & Raised Pedal Slide Channels (CKP-05)
    floor_rings = []
    for y in ys[1:-1]:
        w = max(0.24, tub_wall_x(y, -0.02, inset=0.026))
        floor_rings.append([(-w, y, -0.034), (0.0, y, -0.040), (w, y, -0.034)])
    c.skin("Belly structural liner", floor_rings, "paint", thickness=0.006, smooth=False)

    for fy in (-0.96, -0.70, -0.44, -0.18, 0.08, 0.26):
        fw = tub_wall_x(fy, -0.015, inset=0.032)
        c.rod("Floor tubular crossbeam", (-fw, fy, -0.018), (fw, fy, -0.018), .010, "tubular", 12)
    c.rod("Floor centre keel tube", (0.0, -0.98, -0.026), (0.0, 0.305, -0.026), .012, "tubular", 14)

    for side in (-1, 1):
        c.box("Heel trough base", (side * .128, -.105, -.002), (.118, .540, .012), "paint", .002)
        for wall_s in (-1, 1):
            c.box("Heel trough lip", (side * .128 + wall_s * .056, -.105, .014), (.007, .528, .022), "paint", .002)
        for i in range(4):
            c.box("Tread serration", (side * .128 + (i - 1.5) * .024, -.105, .005), (.004, .515, .0035), "steel", .001)

    # 5. Compact Rounded Forward Anti-Glare Cowl Hood (R1-02/R1-04: flush behind tubular panel arch, zero green sliver)
    cowl_y0 = PANEL_Y + 0.006
    cowl_ys = [cowl_y0 + i * (CANOPY_WS_FOOT_Y - 0.001 - cowl_y0) / 14.0 for i in range(15)]
    cowl_rings = []
    for cy in cowl_ys:
        z_s = canopy_sill_z(min(CANOPY_WS_FOOT_Y, cy))
        t_y = max(0.0, (cy - cowl_y0) / max(1e-4, CANOPY_WS_FOOT_Y - 0.001 - cowl_y0))
        ox_cowl = fuselage_outer_x(cy, min(0.49, z_s), fuse_bvh)
        w_out = min(ox_cowl - 0.008, quarter_sill_x(cy) - 0.004)
        row = []
        for k in range(17):
            u = -1.0 + 2.0 * k / 16.0
            cx = u * w_out
            arch_z = 0.576 - 0.106 * (u * u) - 0.022 * (u ** 4)
            fwd_z = (0.562 - 0.006 * t_y) - (abs(u) ** 1.80) * max(0.0, (0.562 - 0.006 * t_y) - (z_s + 0.001))
            cz = arch_z * (1.0 - min(1.0, t_y * 2.2)) + fwd_z * min(1.0, t_y * 2.2)
            h_can, _, _, _ = canopy_bvh.ray_cast(Vector((cx, cy, 0.35)), Vector((0.0, 0.0, 1.0)), 1.0)
            if h_can is not None:
                cz = min(cz, h_can.z - 0.007)
            ft = fuselage_top_z(cx, cy, fuse_bvh)
            if ft is not None and cy < CANOPY_WS_FOOT_Y - 0.022:
                cz = max(cz, min(h_can.z - 0.007 if h_can else cz, ft + 0.005))
            elif ft is not None:
                cz = min(cz, ft - 0.008)
            cz = max(z_s - 0.020, cz)
            row.append((cx, cy, cz))
        cowl_rings.append(row)
    c.skin("Forward anti-glare cowl deck", cowl_rings, "frame", thickness=0.006, smooth=True)

    # Flush side forward cheek seals closing PANEL_Y shoulders cleanly under cowl deck & sill (no sticking tab!)
    z_sill_p = canopy_sill_z(PANEL_Y) - 0.004
    for side in (-1, 1):
        cheek_zs = [0.275, 0.350, 0.440, 0.485, z_sill_p]
        pxs = [0.230, 0.240, 0.215, 0.175, 0.130]
        c_rows = []
        for z_c, px in zip(cheek_zs, pxs):
            ox_ch = fuselage_outer_x(PANEL_Y + 0.010, min(0.49, z_c), fuse_bvh)
            wx = min(ox_ch - 0.006, max(px + 0.015, smooth_sill_at(PANEL_Y) + 0.010))
            p_in = (side * px, PANEL_Y + 0.010, z_c)
            p_out = (side * wx, PANEL_Y + 0.010, z_c)
            c_rows.append([p_in, p_out] if side > 0 else [p_out, p_in])
        c.skin("Forward panel side cheek", c_rows, "paint", thickness=0.006, smooth=False)

    # 6. Seamless Un-Notched Aft Radio/Equipment Shelf Sealing Behind Seat Shoulders (CKP-09!)
    aft_ys = [-1.248 + i * (-0.762 - (-1.248)) / 20.0 for i in range(21)]
    aft_rings = []
    for ay in aft_ys:
        z_s = canopy_sill_z(max(CANOPY_REAR_END_Y, min(CANOPY_WS_FOOT_Y, ay))) - 0.004
        hw = smooth_sill_at(ay) + 0.008  # tucks cleanly into sidewall & rear roof -> ZERO sky/magenta pinholes!
        aft_rings.append([((-1.0 + 2.0 * k / 10.0) * hw, ay, z_s + 0.010 * (1.0 - (-1.0 + 2.0 * k / 10.0) ** 2))
                          for k in range(11)])
    c.skin("Aft radio equipment deck", aft_rings, "paint", thickness=0.007, smooth=True)
    # Lower aft vertical skirt wall from floor up to aft radio deck at y=-0.815 behind seat shoulders
    skirt_z0, skirt_z1 = 0.140, canopy_sill_z(-0.815) + 0.004
    w_sk = smooth_sill_at(-0.815) + 0.002
    c.plate("Aft shoulder seal bulkhead",
            [(-w_sk, skirt_z0), (w_sk, skirt_z0), (w_sk, skirt_z1), (-w_sk, skirt_z1)],
            -0.822, .010, "paint", .002)

    z_rsi_deck = canopy_sill_z(-1.02) + 0.004
    c.box("RSI-4 radio chassis", (0.0, -1.02, z_rsi_deck + 0.040), (.21, .17, .080), "frame", .005)
    c.box("Rear battery box", (0.0, -1.16, z_rsi_deck + 0.026), (.15, .10, .052), "black", .004)

    # 7. Open Welded KhMA Tubular-Steel Warren Sidewall Truss (upper longeron tucked under sill z=0.464!)
    truss_ys = [-0.94, -0.68, -0.42, -0.16, 0.045]

    def truss_x(y: float, z: float) -> float:
        return min(0.312, tub_wall_x(y, z, inset=0.026))

    for side in (-1, 1):
        for z_lon, rad in ((0.464, 0.0105), (0.022, 0.0120)):
            pts = [(side * truss_x(y, z_lon), y, z_lon) for y in truss_ys]
            c.tube("Yak tubular longeron", pts, rad, "tubular", 3)
            for px, py, pz in pts:
                ox = side * (tub_wall_x(py, pz, inset=0.016))
                c.rod("Longeron wall bracket", (px, py, pz), (ox, py, pz), .0065, "paint", 10)
        for i, y_st in enumerate(truss_ys):
            x_hi, x_lo = side * truss_x(y_st, 0.464), side * truss_x(y_st, 0.022)
            c.rod("Yak vertical truss strut", (x_lo, y_st, 0.022), (x_hi, y_st, 0.464), .0090, "tubular", 12)
            if i < len(truss_ys) - 1:
                y_nx = truss_ys[i + 1]
                (z0, z1) = (0.022, 0.464) if i % 2 == 0 else (0.464, 0.022)
                c.rod("Yak diagonal truss", (side * truss_x(y_st, z0), y_st, z0),
                      (side * truss_x(y_nx, z1), y_nx, z1), .0080, "tubular", 12)

        # 8. Waffle-Perforated Curved Metal Rudder Pedals + Riveted Brown Leather Toe Straps (CKP-05)
        px = side * 0.128
        ped_parts = [
            c.strip("Rudder hanger arm L", (px - .036, .125, .248), (px - .036, .094, .036), .010, .011, "steel"),
            c.strip("Rudder hanger arm R", (px + .036, .125, .248), (px + .036, .094, .036), .010, .011, "steel"),
            # Curved metal foot plate + lower heel stop lip
            c.box("Rudder foot plate", (px, .090, .092), (.084, .012, .112), "alloy", .003, rotation=(.14, 0, 0)),
            c.box("Rudder heel rest", (px, .078, .034), (.086, .028, .010), "steel", .002),
            # Riveted dark-brown stitched leather toe strap arching cleanly over footplate + steel buckle!
            c.tube("Pedal toe stirrup", [
                (px - .040, .090, .126), (px - .036, .054, .130), (px, .044, .132),
                (px + .036, .054, .130), (px + .040, .090, .126),
            ], .0068, "leather", 4),
            c.box("Pedal strap buckle", (px, .043, .132), (.018, .008, .014), "steel", .0015),
            c.rod("Rudder push rod", (px, .096, .105), (px, .305, .105), .0075, "steel", 12),
        ]
        # Waffle perforation dimple pattern across the metal pedal face
        for gx in (-0.024, 0.0, 0.024):
            for gz in (0.056, 0.082, 0.108, 0.132):
                ped_parts.append(c.disk("Pedal perforation", (px + gx, .083, gz), .0052, .003, "black", 10, (0, 1, 0)))
        c.animated_specs.append(("RudderPedalLeft" if side < 0 else "RudderPedalRight", ped_parts, (px, .125, .248), None))

    join_meshes("Rudder crossbar assembly", [
        c.rod("Rudder overhead crossbar", (-tub_wall_x(0.125, 0.248, inset=0.028), .125, .248),
              (tub_wall_x(0.125, 0.248, inset=0.028), .125, .248), .012, "tubular", 16),
        c.rod("Rudder adjuster spindle", (0.0, .125, -.018), (0.0, .125, .252), .010, "steel", 14),
    ], c.group)

    # 9. Contoured 8 mm Steel Armour Backplate + Vertically-Ribbed Quilted Leather Backrest & Harness (CKP-07)
    y_arm = SEAT_ARMOUR_Y
    c.plate("Seat back armour", ARMOUR_XZ, y_arm, .011, "paint", .003)
    for side in (-1, 1):
        c.rod("Seat guide rail", (side * .172, y_arm + .026, -.018), (side * .172, y_arm + .026, .495), .0095, "steel", 12)
        c.rod("Seat armour brace", (side * .168, y_arm - .002, .460), (side * .178, -0.960, .488), .009, "tubular", 10)

    # Rounded dark-brown leather pilot headrest bolster mounted cleanly on upper head armour
    c.box("Headrest mounting plate", (0.0, y_arm + .016, .646), (.154, .010, .106), "frame", .003)
    c.tube("Headrest leather pad", [(-.058, y_arm + .034, .648), (0.0, y_arm + .040, .650), (.058, y_arm + .034, .648)],
           .042, "leather", 4)

    # Riveted alloy seat pan, parachute cushion & vertically-ribbed quilted leather backrest cushion
    c.box("Seat pan", (0.0, -.592, .105), (.365, .320, .046), "paint", .018)
    c.box("Seat cushion", (0.0, -.588, .140), (.314, .272, .040), "leather", .016, smooth=True)
    c.box("Seat back", (0.0, -.754, .332), (.342, .032, .378), "paint", .012, (.10, 0, 0))
    # 6 vertically-ribbed stitched dark-brown leather bolster cushions across the seat back!
    for k in range(6):
        rx = -0.125 + k * 0.050
        c.tube("Quilted leather seat rib", [
            (rx, -.720, .165), (rx, -.732, .265), (rx, -.744, .365), (rx, -.754, .475),
        ], .024, "leather", 4)

    # Smoothly curved naturally draped 4-point VVS canvas harness straps cleanly IN FRONT OF quilted leather ribs!
    for side in (-1, 1):
        c.box("Seat side lip", (side * .170, -.588, .164), (.028, .290, .092), "paint", .010)
        web = [
            (side * .076, -.734, .492),
            (side * .074, -.716, .445),
            (side * .070, -.702, .380),
            (side * .064, -.686, .310),
            (side * .054, -.666, .240),
            (side * .038, -.618, .178),
            (side * .022, -.566, .162),
        ]
        c.skin("VVS shoulder harness", [[(x - .017, y, z), (x, y + .004, z + .003), (x + .017, y, z)]
                                        for x, y, z in web], "webbing", .004, smooth=True)
        # Lap belt straps draping cleanly from seat sides to central buckle
        lap = [
            (side * .156, -.615, .168), (side * .105, -.586, .165), (side * .036, -.556, .162),
        ]
        c.skin("VVS lap harness", [[(x, y - .016, z), (x, y, z + .004), (x, y + .016, z)] for x, y, z in lap],
               "webbing", .004, smooth=True)
    c.disk("Harness buckle", (0.0, -.552, .162), .022, .014, "steel", 18, (0, 0, 1))

    # 10. Authentic Yak-1 Sleek Tall-Oval Cord-Wrapped Spade-Loop Control Stick + Central Stepped Brake Paddle (R1-10)
    join_meshes("Control column pivot fork", [
        c.box("Control column floor base", (0.0, -.330, -.004), (.136, .136, .024), "paint", .004),
        c.disk("Stick dust boot collar", (0.0, -.330, .018), .050, .022, "olive", 18, (0, 0, 1)),
        c.disk("Stick dust boot mid", (0.0, -.328, .036), .040, .020, "olive", 16, (0, 0, 1)),
        c.disk("Stick dust boot top", (0.0, -.326, .052), .026, .018, "olive", 16, (0, 0, 1)),
    ], c.group)

    # Sleek narrow tall-oval horseshoe spade-loop wrapped in olive braided cord (NO fat puffy bagel donut, R1-10!)
    # Open horseshoe arc rising cleanly from painted cast lower yoke to machined top crown
    loop_pts = []
    for i in range(25):
        a = -math.pi * 0.42 + (math.tau * 0.92) * i / 24.0
        lx = 0.033 * math.cos(a)
        lz = 0.408 + 0.058 * math.sin(a)
        ly = -0.280 - 0.006 * math.sin(a)
        loop_pts.append((lx, ly, lz))

    col_parts = [
        c.tube("Control column shaft", [
            (0.0, -.330, .020), (0.0, -.318, .130), (0.0, -.296, .240), (0.0, -.284, .344),
        ], .0135, "tubular", 4),
        # Narrow painted A-14 cast lower saddle yoke joining shaft to open horseshoe spade-loop
        c.box("Stick spade saddle", (0.0, -.282, .346), (.034, .028, .026), "paint", .004),
        c.rod("Stick yoke arm L", (-.014, -.281, .352), (-.024, -.280, .362), .0070, "paint", 10),
        c.rod("Stick yoke arm R", (.014, -.281, .352), (.024, -.280, .362), .0070, "paint", 10),
        # Sleek Yak-1 cord-wrapped tall-oval spade-loop grip (r=0.0080 -> authentic slim handle!)
        c.tube("Yak stick handle", loop_pts, .0080, "cord", 3),
        # Machined upper cast alloy firing crown + ShVAK / ShKAS weapon buttons (sim_il2_yak1_panel_controls_4k.jpg)
        c.box("Stick trigger crown", (0.0, -.285, .465), (.024, .020, .016), "alloy", .003),
        c.disk("ShVAK cannon trigger", (0.0, -.274, .468), .0058, .009, "red", 14, (0, 1, 0)),
        c.disk("ShKAS MG trigger", (.010, -.275, .457), .0045, .008, "steel", 12, (0, 1, 0)),
        # Iconic central vertical stepped double-paddle pneumatic wheel-brake lever inside open loop!
        c.box("Brake lever upper spine", (0.0, -.268, .392), (.008, .010, .062), "steel", .0015),
        c.box("Brake lever lower paddle", (0.0, -.260, .404), (.018, .007, .022), "alloy", .0015),
        c.box("Brake lever upper paddle", (0.0, -.256, .428), (.018, .007, .020), "alloy", .0015),
    ]
    c.animated_specs.append(("ControlColumn", col_parts, (0.0, -.330, .020), None))

    def wall_x_fn(side: int, y: float, z: float) -> float:
        # Stay cleanly inside Painted cockpit sidewall chord (inset=0.044) -> zero skin penetration!
        return side * tub_wall_x(y, z, inset=0.044)

    return wall_x_fn


# ---------------------------------------------------------------------------
# Synchronized Early Yak-1 Arched Windscreen & Greenhouse Canopy (CKP-02)
# ---------------------------------------------------------------------------


def build_canopy(c: Yak1ShowcaseCockpit) -> None:
    """Build smooth arched 64 mm armoured windscreen, curved brow skylight, twin perforated
    upper-corner struts, intermediate curved hood arch & watertight rear turtledeck lining.
    """
    def glass_inward(d: Vector) -> Vector:
        return Vector((-d.z, 0.0, d.x)).normalized()

    # 1. Arched flat 64 mm Armoured Windscreen (`ArmourPane`) matching exterior 1:1 (smooth 17-pt arch, R1-10)
    outline = armour_arch_outline(17)  # bl, br, arch_stbd -> arch_port
    c.pane("ArmourPane", [tuple(p) for p in outline])
    pane_n = (outline[1] - outline[0]).cross(outline[2] - outline[0]).normalized()
    if pane_n.y > 0:
        pane_n = -pane_n  # aft/inward toward pilot

    # Tinted green laminated 64 mm armoured glass edge surround
    n_arm = len(outline)
    arm_back = [tuple(p + pane_n * 0.018) for p in outline]
    c.mesh("ArmourEdge", [*[tuple(p) for p in outline], *arm_back],
           [(i, (i + 1) % n_arm, n_arm + (i + 1) % n_arm, n_arm + i) for i in range(n_arm)],
           "armour_edge", smooth=False)

    # 2. Curved Side Quarter Panes + Panoramic Curved Brow Skylight (`QuarterPanes`)
    q_objs = []
    for sign, sfx in ((-1.0, "L"), (+1.0, "R")):
        grid = [[tuple(quarter_pane(sign, h / 6, v / 8)) for v in range(9)] for h in range(7)]
        q_objs.append(c.skin(f"Windscreen quarter {sfx}", grid, "glass", smooth=True))
    brow_grid = [[tuple(brow_pane(-1.0 + 2.0 * iu / 12.0, iv / 4.0)) for iv in range(5)] for iu in range(13)]
    q_objs.append(c.skin("Windscreen brow skylight", brow_grid, "glass", smooth=True))
    c.live.append(join_meshes("QuarterPanes", q_objs, c.group))

    # 3. Sliding Hood & Larger Rear Trapezoidal-D Side Glazing (`HoodPane`)
    #    Use identical 2x-subdivided REAR_WINDOW loop for glazing, rim & rear roof side -> 0.00 deg2 see-through!
    hood_ys = [CANOPY_WS_BOW_Y + (CANOPY_HOOD_REAR_Y - CANOPY_WS_BOW_Y) * k / 12.0 for k in range(13)]
    hood_rings = [[tuple(p) for p in canopy_arch_points(y, 25)] for y in hood_ys]
    win_y, win_z = (sum(p[i] for p in REAR_WINDOW) / len(REAR_WINDOW) for i in (0, 1))
    dense_win = []
    for i, (y0, z0) in enumerate(REAR_WINDOW):
        y1, z1 = REAR_WINDOW[(i + 1) % len(REAR_WINDOW)]
        for k in range(2):
            f = k / 2.0
            dense_win.append((y0 + (y1 - y0) * f, z0 + (z1 - z0) * f))
    win_out = [*dense_win, dense_win[0]]
    win_ring = [*dense_win, dense_win[0]]
    live = [c.skin("Sliding hood glazing", hood_rings, "glass", smooth=True)]
    for sign, sfx in ((-1.0, "L"), (+1.0, "R")):
        def _rear_pt(yy: float, zz: float) -> tuple[float, float, float]:
            p = rear_surface(yy, zz, sign)
            q = rear_surface(yy, zz + 0.004, sign)
            n = Vector((0.0, 1.0, 0.0)).cross(q - p).normalized()
            if n.x * sign < 0.0:
                n = -n
            return tuple(p - n * 0.002)

        live.append(c.skin(f"Rear window glazing {sfx}", [
            [_rear_pt(win_y + (y - win_y) * k, win_z + (z - win_z) * k) for y, z in win_out]
            for k in (0.0, 0.55, 1.00)], "glass", smooth=True))
    c.live.append(join_meshes("HoodPane", live, c.group))

    # 4. Watertight Solid Rear Razorback Turtledeck Interior Shell (overlaps rear bow & aft bulkhead!)
    def roof_top(y: float) -> float:
        return canopy_crown_z(max(CANOPY_REAR_END_Y, min(CANOPY_HOOD_REAR_Y, y))) - 0.028

    def roof_edge(y: float, z: float) -> tuple[float, float]:
        lo, hi = 1.0, 6.0
        for _ in range(24):
            k = (lo + hi) * 0.5
            yy, zz = win_y + (y - win_y) * k, win_z + (z - win_z) * k
            y_c = max(CANOPY_REAR_END_Y, min(CANOPY_HOOD_REAR_Y, yy))
            inside = (CANOPY_REAR_END_Y - 0.004) < yy < (CANOPY_HOOD_REAR_Y + 0.008) and (canopy_sill_z(y_c) - 0.014) < zz < roof_top(y_c)
            lo, hi = (k, hi) if inside else (lo, k)
        return win_y + (y - win_y) * lo, win_z + (z - win_z) * lo

    outer_pts = [roof_edge(y, z) for y, z in dense_win]
    for cy, cz in ((CANOPY_HOOD_REAR_Y + 0.008, canopy_sill_z(CANOPY_HOOD_REAR_Y) - 0.018),
                   (CANOPY_HOOD_REAR_Y + 0.008, roof_top(CANOPY_HOOD_REAR_Y)),
                   (CANOPY_REAR_END_Y - 0.018, canopy_sill_z(CANOPY_REAR_END_Y) - 0.022),
                   (CANOPY_REAR_END_Y - 0.018, roof_top(CANOPY_REAR_END_Y))):
        want = math.atan2(cz - win_z, cy - win_y)
        i = min(range(len(dense_win)), key=lambda k: abs(math.remainder(math.atan2(dense_win[k][1] - win_z, dense_win[k][0] - win_y) - want, math.tau)))
        outer_pts[i] = (cy, cz)
    outer_ring = [*outer_pts, outer_pts[0]]
    for sign, sfx in ((-1.0, "L"), (+1.0, "R")):
        rings = []
        for t in (0.0, 0.33, 0.66, 1.0):
            row = []
            for (y, z), (ey, ez) in zip(win_ring, outer_ring):
                yy = max(CANOPY_REAR_END_Y, min(CANOPY_HOOD_REAR_Y, y + (ey - y) * t))
                q = rear_surface(yy, z + (ez - z) * t, sign)
                row.append((q.x - sign * 0.0035, y + (ey - y) * t, q.z))
            rings.append(row)
        c.skin(f"Rear roof side {sfx}", rings, "canopy", thickness=0.005, smooth=True)
        c.mitred_bar(f"Rear window rim {sfx}", [rear_surface(y, z, sign) for y, z in dense_win],
                     [(-0.007, 0.0004), (0.018, 0.0010), (0.018, 0.0075), (0.012, 0.0095), (-0.004, 0.0095), (-0.007, 0.0075)],
                     lambda _d, n=sign: Vector((-n, 0.0, -0.35)).normalized(), "canopy",
                     closed=True, outward_from=rear_surface(win_y, win_z, sign))

    crown = []
    for k in range(11):
        y = (CANOPY_HOOD_REAR_Y + 0.008) + ((CANOPY_REAR_END_Y - 0.004) - (CANOPY_HOOD_REAR_Y + 0.008)) * k / 10.0
        y_c = max(CANOPY_REAR_END_Y, min(CANOPY_HOOD_REAR_Y, y))
        a, b = rear_surface(y_c, roof_top(y_c) - 0.014, -1.0), rear_surface(y_c, roof_top(y_c) - 0.014, 1.0)
        mid = [p for p in canopy_arch_points(y_c, 45) if a.x < p.x < b.x and p.z > a.z]
        pts = [a, *mid, b]
        row = []
        for j in range(15):
            u = j / 14.0 * (len(pts) - 1)
            i = min(int(u), len(pts) - 2)
            q = pts[i].lerp(pts[i + 1], u - i)
            row.append((q.x, y, q.z - 0.005))
        crown.append(row)
    c.skin("Rear roof crown", crown, "canopy", thickness=0.004, smooth=True)

    # 5. Crisp Mitred Smooth A-14 Canopy Framing (front bow, AUTHENTIC mid-hood arch, rear bow,
    #    upper-shoulder hood rails, lower rails, arched windscreen frame & perforated corner struts!)
    def tee(flange: float, web: float, depth: float) -> list[tuple[float, float]]:
        f, w = flange * 0.5, web * 0.5
        return [
            (-f, 0.0005), (f, 0.0005), (f, 0.0028), (w + 0.0018, 0.0040),
            (w, depth - 0.0015), (w - 0.0015, depth), (-w + 0.0015, depth), (-w, depth - 0.0015),
            (-w - 0.0018, 0.0040), (-f, 0.0028),
        ]

    main_sec = tee(0.023, 0.010, 0.011)
    mid_sec = tee(0.018, 0.0085, 0.0095)
    sill_sec = tee(0.022, 0.012, 0.012)
    sh_sec = tee(0.015, 0.0075, 0.009)

    shadows = []
    for b_y, b_sec, b_name in (
        (CANOPY_WS_BOW_Y, main_sec, "Hood bow front"),
        (CANOPY_HOOD_MID_Y, mid_sec, "Hood bow mid"),
        (CANOPY_HOOD_REAR_Y, main_sec, "Hood bow rear"),
    ):
        # Smooth 41-point arch curves so front & outer canopy bows read smoothly curved (R1-10)
        pts = list(reversed(canopy_arch_points(b_y, 41)))
        c.mitred_bar(b_name, pts, b_sec, glass_inward, "canopy")
        shadows.append(c.tube("Canopy bow shadow", [tuple(p) for p in pts], .005, "canopy", 2))

    # Flush recessed lightening-hole discs along the main windscreen bow inner channel (zero protruding buttons, R1-10)
    bow_pts = canopy_arch_points(CANOPY_WS_BOW_Y, 41)
    for k in (6, 10, 14, 26, 30, 34):
        bp = bow_pts[k]
        inw = Vector((-bp.x, 0.0, -(bp.z - 0.52))).normalized()
        c.disk("Bow lightening hole", tuple(bp + inw * 0.0108), .0042, .0006, "black", 12, tuple(inw))

    hood_arch = [canopy_arch_points(y, 25) for y in hood_ys]
    for side_idx, s_sign, name in ((0, -1.0, "Sliding rail web L"), (24, +1.0, "Sliding rail web R")):
        inw = Vector((-s_sign, 0.0, 0.0))
        c.mitred_bar(name, [r[side_idx] for r in hood_arch], sill_sec, lambda _d, n=inw: n, "canopy")

    # Windscreen quarter sill rails + twin perforated upper-corner diagonal struts (armour -> main bow)
    # NO upper-shoulder longitudinal rail on sliding hood (matches Zadorozhny museum & 1942 manual, R1-03/R1-06!)
    for sign, sfx in ((-1.0, "L"), (+1.0, "R")):
        q_sill = [quarter_pane(sign, k / 6.0, 0.0) for k in range(7)]
        c.mitred_bar(f"Windscreen quarter sill {sfx}", q_sill, sill_sec,
                     lambda _d, s=sign: Vector((-s, 0.0, 0.0)), "canopy")
        corner_pts = [brow_pane(sign, k / 7.0) for k in range(8)]
        c.mitred_bar(f"Windscreen frame corner {sfx}", corner_pts, sh_sec,
                     lambda _d, s=sign: Vector((-s * 0.5, -0.2, -0.85)).normalized(), "canopy")
        # Flush recessed circular lightening-hole discs seated cleanly on inner strut web (zero button knobs, R1-10!)
        for k in (2, 3, 4, 5):
            cp = corner_pts[k]
            inw_c = Vector((-sign * 0.5, -0.2, -0.85)).normalized()
            c.disk("Corner strut lightening hole", tuple(cp + inw_c * 0.0088),
                   .0034, .0006, "black", 12, tuple(inw_c))

    # Four true structural A-14 windscreen rebate bars meeting at real corners (bar_ends = 0, no center brow bar!)
    centre = sum(outline, Vector()) / len(outline)
    screen_sec = [
        (-0.010, 0.0005), (0.002, 0.0005), (0.002, 0.014), (0.000, 0.016),
        (-0.008, 0.016), (-0.009, 0.014), (-0.009, 0.005), (-0.010, 0.0038),
    ]
    bl, br = outline[0], outline[1]
    top_arch = list(reversed(outline[2:]))  # port top corner -> arch crown -> stbd top corner
    c.mitred_bar("Windscreen frame bottom", [bl, br], screen_sec, lambda _d: pane_n, "canopy", outward_from=centre)
    c.mitred_bar("Windscreen frame post L", [bl, top_arch[0]], screen_sec, lambda _d: pane_n, "canopy", outward_from=centre)
    c.mitred_bar("Windscreen frame post R", [br, top_arch[-1]], screen_sec, lambda _d: pane_n, "canopy", outward_from=centre)
    c.mitred_bar("Windscreen frame arch", top_arch, screen_sec, lambda _d: pane_n, "canopy", outward_from=centre)
    shadows.append(c.tube("Windscreen shadow", [tuple(p) for p in outline + [outline[0]]], .005, "canopy", 2))
    c.live.append(join_meshes("CabinShadowCanopy", shadows, c.group))


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: Yak1ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    rings = []
    for y in (-1.23, -0.82, -0.42, -0.05, 0.30):
        ox = min(0.365, fuselage_outer_x(y, 0.30, fuse_bvh) - 0.024)
        z_s = canopy_sill_z(max(CANOPY_REAR_END_Y, min(CANOPY_WS_FOOT_Y, y)))
        rings.append([
            (ox * 0.60, y, z_s), (ox, y, .26), (.65 * ox, y, -.04),
            (-.65 * ox, y, -.04), (-ox, y, .26), (-ox * 0.60, y, z_s),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", PANEL_XZ, PANEL_Y + .014, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", ARMOUR_XZ, SEAT_ARMOUR_Y - .008, .010, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    rake_deg = math.degrees(math.atan2(CANOPY_WS_FOOT_Y - CANOPY_WS_ARMOUR_TOP_Y, CANOPY_ARMOUR_TOP_Z - CANOPY_ARMOUR_BOT_Z))
    print(f"[yak1-cockpit] ArmourPane rake {rake_deg:.2f} deg from vertical")

    with tempfile.TemporaryDirectory(prefix="yak1_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "yak1_cockpit_atlas.png")
        subprocess.run(
            ["python3", __file__, "--gen-maps-dir", str(tmp_dir), "--atlas-out", atlas_path],
            check=True,
        )
        surface_maps = {
            key: (
                str(tmp_dir / f"{key}_alb.png"),
                str(tmp_dir / f"{key}_nrm.png"),
                str(tmp_dir / f"{key}_orm.png"),
            )
            for key in ("crinkle", "a14", "tubular", "frame", "wall", "olive", "leather", "cord", "wood", "rubber")
        }

        c = Yak1ShowcaseCockpit(atlas_path, surface_maps)
        wall_x_fn = build_tub_and_spaceframe(c, ext)
        build_canopy(c)
        build_panel_and_sight(c)
        build_sidewall_controls(c, wall_x_fn)
        build_shadow_proxy(c, ext)
        c.export(output)


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_yak1_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/yak1/model/yak1_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/yak1/model/yak1_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
