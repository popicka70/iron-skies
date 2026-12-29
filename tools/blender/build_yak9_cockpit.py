"""Build the Yakovlev Yak-9D (`yak9`) hero 3D cockpit GLB (Spec 0152, Protected ADR-0015).

Fitted directly to `yak9_lod0.glb` exterior BVHs (`Canopy`, `CanopyHoodGlass`,
`RearCanopyGlass`, `FuselageFront`, `FuselageCenter`, `FuselageRear`) and sharing the
exact Yak-9D canopy geometry contract from `build_yak9.py` & `yak9_canopy_shape.py`:
- Iconic Yak-9D 64 mm flat raked front armoured windscreen (`ArmourPane`, 44.8 deg) +
  curved side `QuarterPanes` + 33-seg A-14 sliding glasshouse bows with perforated inner
  flanges, overhead rear-view mirror, upper corner turnbuckles & port canopy lock lever +
  bottom/top-clamped beveled green 64 mm rear armoured glass (`RearArmourPane`) over
  detailed RSI-4 radio boxes.
- Authentic matte-satin Soviet A-14 steel-grey interior over welded KhMA tubular-steel
  Warren truss, weathered dark floorboards, perforated cast-alloy pedals with leather
  straps, cord-wrapped loop spade `ControlColumn` with dust boot, and pressed A-14 bucket
  seat with vertically-pleated leather backrest & naturally draped 4-point harness.
- Modularized into `yak9_cockpit_panel.py` (authentic 1944 Рис. 81 Cyrillic panel +
  rubber-gripped cross-bar + ventilation ducts + olive-green PBP-1A sight) and
  `yak9_cockpit_consoles.py` (authentic port/starboard truss controls, stick, pedals,
  seat & rear RSI-4 bay).

100% original Iron Skies artwork (Protected, ADR-0015).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python-exit-code 1 --python tools/blender/build_yak9_cockpit.py
"""

from __future__ import annotations

import argparse
import math
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from yak9_cockpit_panel import (  # noqa: E402
    ATLAS_CELL,
    ATLAS_COLS,
    ATLAS_SIZE,
    ATLAS_SLOTS,
    PANEL_XZ,
    PANEL_Y,
    YAK9_PLACARDS,
    build_panel_and_sight,
    generate_yak9_atlas,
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
    from build_yak9 import (  # noqa: E402
        CANOPY_ARMOUR_BOT_X,
        CANOPY_ARMOUR_BOT_Z,
        CANOPY_ARMOUR_TOP_X,
        CANOPY_ARMOUR_TOP_Z,
        CANOPY_HOOD_REAR_Y,
        CANOPY_REAR_END_Y,
        CANOPY_SILL_Z_MID,
        CANOPY_WS_BOW_Y,
        CANOPY_WS_FOOT_Y,
        canopy_arch_points,
        canopy_half_width,
        canopy_sill_z,
    )
    from cockpit_card_audit import (  # noqa: E402
        CardRegistry,
        audit_cards,
        create_card,
        pilot_eye_blender,
        placard_uv_corners,
        set_card_uvs,
        unregistered_atlas_objects,
    )
    from yak9_canopy_shape import rear_armour_corners, rear_foot_curve, rear_rings  # noqa: E402
    from yak9_cockpit_consoles import (  # noqa: E402
        build_floor_pedals_stick_seat,
        build_sidewall_controls,
    )

CARD_AUDIT_ID = "yak9"
# Authoritative Yak-9D hero pilot eye datum (Blender: +X stbd, +Y nose, +Z up)
EYE_BLENDER = (0.000, -0.400, 0.720)
SEAT_ARMOUR_Y = -0.680
ARMOUR_XZ = [(-.205, .210), (.205, .210), (.215, .520), (-.215, .520)]


def generate_surface_maps(tmp_dir: Path) -> dict[str, tuple[str, str, str]]:
    """Synthesize seamless 512x512 Soviet VVS Yak-9D PBR maps (matte A-14, no corduroy weave!)."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(19449)
    n = 512

    def _tile_noise(scale: int) -> np.ndarray:
        grid = rng.normal(0.0, 1.0, (scale, scale)).astype(np.float32)
        img = Image.fromarray(((grid - grid.min()) / max(1e-5, grid.max() - grid.min()) * 255).astype(np.uint8))
        up = np.asarray(img.resize((n, n), Image.Resampling.BICUBIC), dtype=np.float32) / 255.0
        return up - up.mean()

    def _height_to_normal(h: np.ndarray, strength: float) -> np.ndarray:
        dx = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) * 0.5 * strength
        dy = (np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)) * 0.5 * strength
        nz = np.ones_like(h)
        nx, ny = -dx, dy
        inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
        rgb = np.stack([(nx * inv * 0.5 + 0.5), (ny * inv * 0.5 + 0.5), (nz * inv * 0.5 + 0.5)], axis=-1)
        return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)

    # 1. Matte Dark Charcoal-Slate Instrument Panel Enamel (#212529)
    crinkle_h = 0.50 * _tile_noise(140) + 0.34 * _tile_noise(64) + 0.18 * _tile_noise(24)
    crinkle_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_albedo[..., 0] = np.clip(32 + crinkle_h * 16, 16, 54)
    crinkle_albedo[..., 1] = np.clip(36 + crinkle_h * 16, 18, 58)
    crinkle_albedo[..., 2] = np.clip(40 + crinkle_h * 16, 20, 62)
    crinkle_nrm = _height_to_normal(crinkle_h, 2.4)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(180 + crinkle_h * 24, 144, 224)
    crinkle_orm[..., 2] = 18

    # 2. Authentic Matte-Satin Soviet A-14 Steel-Grey Interior Enamel (#5a646b)
    a14_h = 0.24 * _tile_noise(120) + 0.46 * _tile_noise(36) + 0.30 * _tile_noise(12)
    a14_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    a14_albedo[..., 0] = np.clip(90 + a14_h * 16, 66, 118)
    a14_albedo[..., 1] = np.clip(100 + a14_h * 18, 74, 128)
    a14_albedo[..., 2] = np.clip(107 + a14_h * 18, 80, 136)
    a14_nrm = _height_to_normal(a14_h, 1.15)
    a14_orm = np.zeros((n, n, 3), dtype=np.uint8)
    a14_orm[..., 0] = 255
    a14_orm[..., 1] = np.clip(148 + a14_h * 22, 114, 188)
    a14_orm[..., 2] = 34

    # 3. Welded KhMA Tubular Steel Truss (satin A-14 steel-grey with subtle painted gleam)
    tube_h = 0.24 * _tile_noise(108) + 0.42 * _tile_noise(28)
    tube_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    tube_albedo[..., 0] = np.clip(94 + tube_h * 16, 70, 122)
    tube_albedo[..., 1] = np.clip(104 + tube_h * 18, 78, 132)
    tube_albedo[..., 2] = np.clip(111 + tube_h * 18, 84, 140)
    tube_nrm = _height_to_normal(tube_h, 1.05)
    tube_orm = np.zeros((n, n, 3), dtype=np.uint8)
    tube_orm[..., 0] = 255
    tube_orm[..., 1] = np.clip(124 + tube_h * 20, 92, 160)
    tube_orm[..., 2] = 68

    # 4. Matte Dark Slate Anti-Glare Cowl Deck & Floorboards (#282c30)
    frame_h = 0.24 * _tile_noise(96) + 0.44 * _tile_noise(24)
    frame_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    frame_albedo[..., 0] = np.clip(40 + frame_h * 14, 24, 60)
    frame_albedo[..., 1] = np.clip(44 + frame_h * 14, 27, 64)
    frame_albedo[..., 2] = np.clip(48 + frame_h * 14, 30, 68)
    frame_nrm = _height_to_normal(frame_h, 1.25)
    frame_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frame_orm[..., 0] = 255
    frame_orm[..., 1] = np.clip(168 + frame_h * 22, 134, 206)
    frame_orm[..., 2] = 32

    # 5. CKP-06: Clean Weathered Matte A-14 Painted Plywood/Fabric Sidewall (ZERO corduroy stripes!)
    wall_h = 0.36 * _tile_noise(64) + 0.44 * _tile_noise(24) + 0.20 * _tile_noise(10)
    wall_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    wall_albedo[..., 0] = np.clip(84 + wall_h * 15, 62, 110)
    wall_albedo[..., 1] = np.clip(93 + wall_h * 15, 70, 120)
    wall_albedo[..., 2] = np.clip(99 + wall_h * 15, 76, 126)
    wall_nrm = _height_to_normal(wall_h, 0.85)
    wall_orm = np.zeros((n, n, 3), dtype=np.uint8)
    wall_orm[..., 0] = 255
    wall_orm[..., 1] = np.clip(196 + wall_h * 18, 166, 228)
    wall_orm[..., 2] = 10

    # 6. Corrugated Matte Black Rubber (Cross-Bar Grips & Cord-Wrapped Stick Loop)
    yy = np.linspace(0, math.tau * 36.0, n, endpoint=False, dtype=np.float32)[:, None]
    rib_wave = np.sin(yy) * np.ones((1, n), dtype=np.float32) * 0.44
    rubber_h = rib_wave + 0.28 * _tile_noise(140) + 0.16 * _tile_noise(48)
    rubber_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    rubber_albedo[..., 0] = np.clip(26 + rubber_h * 11, 14, 42)
    rubber_albedo[..., 1] = np.clip(28 + rubber_h * 11, 15, 44)
    rubber_albedo[..., 2] = np.clip(29 + rubber_h * 11, 16, 46)
    rubber_nrm = _height_to_normal(rubber_h, 2.4)
    rubber_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rubber_orm[..., 0] = 255
    rubber_orm[..., 1] = np.clip(212 + rubber_h * 18, 180, 240)
    rubber_orm[..., 2] = 4

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", crinkle_albedo, crinkle_nrm, crinkle_orm),
        ("a14", a14_albedo, a14_nrm, a14_orm),
        ("tubular", tube_albedo, tube_nrm, tube_orm),
        ("frame", frame_albedo, frame_nrm, frame_orm),
        ("wall", wall_albedo, wall_nrm, wall_orm),
        ("rubber", rubber_albedo, rubber_nrm, rubber_orm),
    ):
        p_a = str(tmp_dir / f"{key}_alb.png")
        p_n = str(tmp_dir / f"{key}_nrm.png")
        p_o = str(tmp_dir / f"{key}_orm.png")
        Image.fromarray(alb, "RGB").save(p_a)
        Image.fromarray(nrm, "RGB").save(p_n)
        Image.fromarray(orm, "RGB").save(p_o)
        out[key] = (p_a, p_n, p_o)
    return out


# ---------------------------------------------------------------------------
# Exterior LOD0 BVH Extraction
# ---------------------------------------------------------------------------


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import yak9_lod0.glb once to extract its canopy and hull BVHs."""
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
            o = bpy.data.objects.get(n)
            if o is None or o.type != "MESH":
                continue
            o.data.calc_loop_triangles()
            mw = o.matrix_world
            verts.extend(mw @ v.co for v in o.data.vertices)
            tris.extend(
                (t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off)
                for t in o.data.loop_triangles
            )
            off += len(o.data.vertices)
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
# Yak-9D Showcase Cockpit Builder Context
# ---------------------------------------------------------------------------


class Yak9ShowcaseCockpit:
    def __init__(self, atlas_path: str, surface_maps: dict[str, tuple[str, str, str]]):
        reset_scene()
        self.group = new_collection("HeroCockpit")
        self.live: list[bpy.types.Object] = []
        self.covers: list[bpy.types.Object] = []
        self.atlas_objects: set[bpy.types.Object] = set()
        self.animated_specs: list[tuple[str, list[bpy.types.Object], tuple[float, float, float], str | None]] = []
        self.cards = CardRegistry()
        self.slots = ATLAS_SLOTS

        crinkle_alb, crinkle_nrm, crinkle_orm = surface_maps["crinkle"]
        a14_alb, a14_nrm, a14_orm = surface_maps["a14"]
        tubular_alb, tubular_nrm, tubular_orm = surface_maps["tubular"]
        frame_alb, frame_nrm, frame_orm = surface_maps["frame"]
        wall_alb, wall_nrm, wall_orm = surface_maps["wall"]
        rubber_alb, rubber_nrm, rubber_orm = surface_maps["rubber"]

        self.mat = {
            "panel_face": image_material("Yak9CockpitPanelFace", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm),
            "panel": image_material("Yak9PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm),
            "paint": image_material("Yak9A14Paint", a14_alb, a14_nrm, uv_scale=2.4, orm_path=a14_orm),
            "tubular": image_material("Yak9A14Tubular", tubular_alb, tubular_nrm, uv_scale=3.0, orm_path=tubular_orm),
            "frame": image_material("Yak9CanopyFrame", frame_alb, frame_nrm, uv_scale=2.8, orm_path=frame_orm),
            "canopy": image_material("Yak9CanopyFramePaint", a14_alb, a14_nrm, uv_scale=2.8, orm_path=a14_orm),
            "wall": image_material("Yak9InteriorWall", wall_alb, wall_nrm, uv_scale=2.8, orm_path=wall_orm),
            "rubber": image_material("Yak9RibbedRubber", rubber_alb, rubber_nrm, uv_scale=5.4, orm_path=rubber_orm),
            "sight_body": material("Yak9SightOlive", (.14, .18, .12), .52, .16),
            "mirror": material("Yak9Mirror", (.78, .82, .84), .06, .94),
            "black": material("Yak9Bakelite", (.024, .025, .027), .38, .04),
            "bakelite_brown": material("Yak9BakeliteBrown", (.072, .036, .022), .42, .03),
            "steel": material("Yak9Steel", (.28, .30, .32), .36, .80),
            "alloy": material("Yak9Alloy", (.46, .48, .50), .32, .84),
            "zinc": material("Yak9Fasteners", (.30, .31, .32), .42, .66),
            "brass": material("Yak9Brass", (.48, .33, .085), .36, .78),
            "red": material("Yak9Red", (.46, .038, .022), .42, .05),
            "yellow": material("Yak9Yellow", (.70, .48, .045), .46, .02),
            "green": material("Yak9Green", (.06, .30, .11), .44, .04),
            "blue": material("Yak9OxygenBlue", (.09, .22, .38), .48, .06),
            "armour_edge": material("Yak9ArmourEdge", (.08, .30, .20), .12, .0, alpha=.58, double_sided=True),
            "refl_edge": material("Yak9ReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "leather": material("Yak9Leather", (.052, .034, .022), .72, .0),
            "webbing": material("Yak9Webbing", (.27, .24, .15), .88, .0, double_sided=True),
            "ink": material("Yak9Needle", (.84, .88, .72), .52, .04),
            "glass": material("CockpitGlass", (.55, .72, .67), .16, alpha=.10, double_sided=True),
            "dial": image_material("Yak9DialAtlas", atlas_path, roughness=.66, metallic=.04),
        }
        for key, mat in self.mat.items():
            if key in {"glass", "armour_edge", "refl_edge", "dial", "mirror"}:
                continue
            self._wire_vertex_ao(mat)

    @staticmethod
    def _wire_vertex_ao(mat: bpy.types.Material) -> None:
        if not mat.use_nodes:
            return
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        bsdf = nodes.get("Principled BSDF")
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

    def mesh(self, name: str, verts, faces, mat_key: str, smooth: bool = False, split_deg: float = 36.0):
        return mesh_object(name, verts, faces, self.group, self.mat[mat_key], smooth=smooth, split_angle_deg=split_deg)

    def card(self, name: str, verts, faces, mat_key: str, facing: str = "eye", kind: str | None = None):
        o = create_card(self.group, name, verts, faces, self.mat[mat_key])
        if kind is None:
            kind = ("needle" if name.startswith("Needle")
                    else "rotor" if name in {"DirectionCard", "CompassCard"} else "card")
        self.cards.add(o, facing, kind)
        return o

    def placard_uv_map(self, slot_key: str):
        spec = YAK9_PLACARDS.get(slot_key)
        if spec is None:
            return ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
        return placard_uv_corners(spec[2])

    def audit_cards(self) -> None:
        stray = unregistered_atlas_objects(self.group, self.cards, [self.mat["dial"]])
        if stray:
            raise RuntimeError("atlas cards built outside card(): " + ", ".join(o.name for o in stray))
        audit_cards(self.cards, pilot_eye_blender(CARD_AUDIT_ID), CARD_AUDIT_ID)

    @staticmethod
    def bevel(o, width: float, segments: int = 2):
        if width > 0:
            mod = o.modifiers.new("Machined edges", "BEVEL")
            mod.width, mod.segments = width, segments
        return o

    def box(self, name: str, xyz, size, mat_key: str, edge: float = .0025, rotation=(0, 0, 0), smooth: bool = False):
        o = self.bevel(box(name, xyz, size, self.group, self.mat[mat_key], rotation), edge)
        if smooth:
            for p in o.data.polygons:
                p.use_smooth = True
        return o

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

    def strip(self, name: str, a, b, width: float, depth: float, mat_key: str):
        a_v, b_v = Vector(a), Vector(b)
        o = self.box(name, (a_v + b_v) / 2, (width, (b_v - a_v).length, depth), mat_key, min(width, depth) * .22)
        o.rotation_mode = "QUATERNION"
        o.rotation_quaternion = (b_v - a_v).to_track_quat("Y", "Z")
        return o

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
        o = self.mesh(
            name,
            [v for ring in rings for v in ring],
            [(i * n + j, i * n + j + 1, (i + 1) * n + j + 1, (i + 1) * n + j)
             for i in range(len(rings) - 1) for j in range(n - 1)],
            mat_key,
            smooth,
        )
        if thickness:
            mod = o.modifiers.new("Skin gauge", "SOLIDIFY")
            mod.thickness, mod.offset = thickness, 0
        return o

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
        o = self.card(name, corners, [(0, 1, 2, 3)], "dial", kind="card")
        corner_uvs = self.placard_uv_map(slot_key)
        set_card_uvs(o, lambda vi: self.uv(slot_key, *corner_uvs[vi]))
        self.atlas_objects.add(o)
        return o

    def placard_front(self, key: str, x: float, y: float, z: float, w: float, h: float, tilt_deg: float = 0.0):
        self.box(f"{key} backing", (x, y + .0022, z), (w + .003, .0030, h + .003), "steel", .0006,
                 rotation=(math.radians(tilt_deg), 0, 0))
        ct, st = math.cos(math.radians(tilt_deg)), math.sin(math.radians(tilt_deg))
        hw, hh = w * 0.5, h * 0.5
        pts = [
            (x - hw, y + hh * st, z - hh * ct),
            (x + hw, y + hh * st, z - hh * ct),
            (x + hw, y - hh * st, z + hh * ct),
            (x - hw, y - hh * st, z + hh * ct),
        ]
        return self.badge(f"{key} label", pts, key=key)

    def placard_side(self, key: str, x: float, y: float, z: float, len_y: float, h_z: float, normal_x: float = 1.0):
        nx = 1.0 if normal_x >= 0 else -1.0
        self.box(f"{key} plate", (x - nx * .0020, y, z), (.0032, len_y + .003, h_z + .003), "steel", .0006)
        hy, hz = len_y * 0.5, h_z * 0.5
        if nx > 0:
            pts = [(x, y - hy, z - hz), (x, y + hy, z - hz), (x, y + hy, z + hz), (x, y - hy, z + hz)]
        else:
            pts = [(x, y + hy, z - hz), (x, y - hy, z - hz), (x, y - hy, z + hz), (x, y + hy, z + hz)]
        return self.badge(f"{key} label", pts, key=key)

    def pane(self, name: str, corners):
        o = self.card(name, corners, [tuple(range(len(corners)))], "glass", facing="any", kind="pane")
        uv = o.data.uv_layers.new(name="UVMap").data
        if len(corners) == 4:
            corner_uvs = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
        else:
            xs, zs = [p[0] for p in corners], [p[2] for p in corners]
            corner_uvs = [((x - min(xs)) / max(1e-5, max(xs) - min(xs)),
                           (z - min(zs)) / max(1e-5, max(zs) - min(zs)))
                          for x, z in zip(xs, zs)]
        for loop in o.data.loops:
            uv[loop.index].uv = corner_uvs[loop.vertex_index]
        self.live.append(o)
        return o

    def face(self, name: str, xyz, r: float, tile: str | None = None):
        verts = self.circle(r)
        o = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "panel")
        o.location = xyz
        uv = o.data.uv_layers.new(name="UVMap").data
        for loop in o.data.loops:
            vx, _, vz = verts[loop.vertex_index]
            u, v = .5 + .5 * vx / r, .5 + .5 * vz / r
            uv[loop.index].uv = self.uv(tile, u, v) if tile else (u, v)
        if tile:
            self.atlas_objects.add(o)
        return o

    def needle(self, name: str, xyz, r: float, width: float = .0014):
        outline = [(-width, -.22 * r), (width, -.22 * r), (width, .54 * r),
                   (0, .93 * r), (-width, .54 * r)]
        o = self.card(name, [(x, 0, z) for x, z in outline], [tuple(range(len(outline)))], "ink")
        o.location = xyz
        self.live.append(o)
        return o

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
            (1.12, .004), (1.12, -.005), (1.08, -.0090), (1.04, -.0118),
            (.99, -.0128), (.92, -.0088), (.88, -.003),
        ]
        n = 32
        verts = [(x + vx, yy, z + vz) for rr, off in profile for vx, yy, vz in self.circle(rr * r, y + off, n)]
        o = self.mesh(
            f"{name} bezel",
            verts,
            [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
             for i in range(len(profile) - 1) for j in range(n)],
            bezel_mat,
            True,
        )
        o.data.materials.append(self.mat["steel"])
        for poly in list(o.data.polygons)[2 * n:3 * n]:
            poly.material_index = 1
        self.face(f"{name} dial", (x, y - .004, z), .94 * r, name)
        self.covers.append(self.face(f"{name} glass", (x, y - .0136, z), .89 * r))
        for dx in (-.79, .79):
            for dz in (-.78, .78):
                self.screw((x + dx * r, y - .004, z + dz * r), .0016)
        if action == "card":
            self.live.append(self.face("DirectionCard", (x, y - .008, z), .78 * r, "Compass"))
            self.box("Lubber index", (x, y - .0110, z + r * .68), (.0018, .0028, .007), "ink", .0004)
        elif action:
            self.needle("Needle" + name, (x, y - .010, z), .89 * r)
            self.disk("Pointer boss", (x, y - .0112, z), .0028, .0020, "black", 14)

    def _assign_cubic_uvs(self, o: bpy.types.Object) -> None:
        mesh = o.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "Yak9DialAtlas"), -1)
        mw = o.matrix_world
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

    def _bake_vertex_ao(self, o: bpy.types.Object) -> None:
        data = o.data
        uv2 = data.uv_layers.get("ContactAO")
        if uv2 is None:
            return
        dial_idx = next((i for i, m in enumerate(data.materials) if m and m.name == "Yak9DialAtlas"), -1)
        col_attr = data.color_attributes.get("Color")
        if col_attr is None:
            col_attr = data.color_attributes.new(name="Color", type="BYTE_COLOR", domain="CORNER")
        uv2_data = uv2.data
        rgba = [1.0] * (len(data.loops) * 4)
        for poly in data.polygons:
            is_dial = poly.material_index == dial_idx
            for li in poly.loop_indices:
                ao = 1.0 if is_dial else max(0.45, min(1.0, uv2_data[li].uv[0] * 1.06))
                base = li * 4
                rgba[base] = ao
                rgba[base + 1] = ao
                rgba[base + 2] = ao
                rgba[base + 3] = 1.0
        col_attr.data.foreach_set("color", rgba)

    def export(self, output: Path) -> None:
        self.audit_cards()
        for o in self.covers:
            o.data.materials[0] = self.mat["glass"]
        self.live.append(join_cockpit_meshes("GaugeGlazing", self.covers, self.group))
        for o in list(self.group.objects):
            bpy.context.view_layer.objects.active = o
            for mod in list(o.modifiers):
                bpy.ops.object.modifier_apply(modifier=mod.name)
            if o not in self.live:
                self._assign_cubic_uvs(o)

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

        triangles = 0
        surfaces = 0
        for o in self.group.objects:
            o.data.calc_loop_triangles()
            triangles += len(o.data.loop_triangles)
            surfaces += len(o.data.materials)
        print(f"[yak9-cockpit] {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Yak-9D Sealed Tub, Welded KhMA Truss & Bottom/Top-Clamped Rear Armour Glass
# ---------------------------------------------------------------------------


def build_tub_and_spaceframe(c: Yak9ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    canopy_bvh = ext["canopy_bvh"]

    ys = [-1.310 + i * (0.240 - (-1.310)) / 38 for i in range(39)]

    def quarter_sill_x(y: float) -> float:
        y_c = max(CANOPY_REAR_END_Y, min(CANOPY_WS_FOOT_Y, y))
        if y_c >= CANOPY_WS_BOW_Y:
            th = max(0.0, min(1.0, (CANOPY_WS_FOOT_Y - y_c) / (CANOPY_WS_FOOT_Y - CANOPY_WS_BOW_Y)))
            return CANOPY_ARMOUR_BOT_X + (0.342 - CANOPY_ARMOUR_BOT_X) * (th ** 0.70)
        return canopy_half_width(y_c)

    def tub_wall_x(y: float, z: float, inset: float = 0.036) -> float:
        ox = fuselage_outer_x(y, max(-0.08, min(0.50, z)), fuse_bvh)
        cw = quarter_sill_x(y)
        limit = ox - inset
        if z > 0.36:
            t_hi = min(1.0, (z - 0.36) / 0.18)
            cw_cap = cw - 0.018 * t_hi - 0.012
            limit = min(limit, cw_cap)
        if y < -0.85:
            limit = min(limit, cw - 0.014)
        return min(0.355, max(0.06, limit))

    def tub_ring(y: float) -> list[tuple[float, float, float]]:
        z_top = canopy_sill_z(max(CANOPY_REAR_END_Y, min(CANOPY_WS_FOOT_Y, y))) - 0.012
        z_bot = -0.065
        zs = [-0.045, 0.060, 0.175, 0.295, 0.410, z_top]
        sb = [(0.0, y, z_bot)]
        for z in zs:
            ins = 0.044 if (y < -1.12 or y > 0.10) else 0.036
            x = tub_wall_x(y, z, inset=ins)
            sb.append((x, y, z))
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        return port + sb

    # Continuous clean matte A-14 interior sidewall liner (NO corduroy stripes!)
    c.skin("Painted cockpit sidewall", [tub_ring(y) for y in ys], "wall", thickness=0.005, smooth=True)

    # Forward engine firewall (y=+0.222, matte dark bulkhead) & aft fuselage bulkhead (y=-1.262)
    fwd_ring = tub_ring(0.222)
    c.plate("Forward engine firewall", [(p[0] * 0.996, min(p[2], 0.495)) for p in fwd_ring], 0.222, .016, "frame", .002)
    aft_ring = tub_ring(-1.260)
    c.plate("Aft fuselage bulkhead", [(p[0] * 0.96, min(p[2], 0.515)) for p in aft_ring], -1.262, .014, "paint", .002)

    # CKP-06: Single clean watertight A-14 cockpit sill coaming (strictly inside outer skin, zero clipping!)
    sill_ys = [-0.710 + i * (CANOPY_WS_FOOT_Y - 0.002 - (-0.710)) / 26.0 for i in range(27)]
    for side in (-1, 1):
        s_in, s_mid, s_out = [], [], []
        for sy in sill_ys:
            z_s = canopy_sill_z(max(CANOPY_REAR_END_Y, min(CANOPY_WS_FOOT_Y, sy)))
            ins = 0.044 if sy > 0.10 else 0.036
            x_wall = tub_wall_x(sy, z_s - 0.012, inset=ins)
            ox_sill = fuselage_outer_x(sy, min(0.50, z_s - 0.004), fuse_bvh) - 0.011
            x_sill = max(x_wall + 0.004, min(quarter_sill_x(sy) - 0.004, ox_sill))
            s_in.append((side * (x_wall - 0.004), sy, z_s - 0.022))
            s_mid.append((side * (0.5 * (x_wall + x_sill)), sy, z_s + 0.002))
            s_out.append((side * x_sill, sy, z_s + 0.005))
        c.skin(
            "Cockpit sill coaming",
            [s_in, s_mid, s_out] if side > 0 else [s_out, s_mid, s_in],
            "paint", thickness=0.005, smooth=True,
        )

    # Dark structural belly floor liner
    floor_rings = []
    for y in ys[1:-1]:
        w = max(0.22, tub_wall_x(y, -0.02, inset=0.030))
        floor_rings.append([(-w, y, -0.042), (0.0, y, -0.048), (w, y, -0.042)])
    c.skin("Belly structural liner", floor_rings, "frame", thickness=0.006, smooth=False)

    # CKP-03: Sealed Forward Anti-Glare Cowl Deck starting cleanly behind panel face (y=0.108..WS_FOOT+0.004)
    # so zero grey lip ever pokes forward through Instrument panel face!
    cowl_ys = [0.108 + i * (CANOPY_WS_FOOT_Y + 0.004 - 0.108) / 14.0 for i in range(15)]
    cowl_rings = []
    for cy in cowl_ys:
        y_cl = min(CANOPY_WS_FOOT_Y, cy)
        z_s = canopy_sill_z(y_cl)
        ox_c = fuselage_outer_x(y_cl, 0.49, fuse_bvh) - 0.008
        w_out = min(ox_c, quarter_sill_x(y_cl) + 0.004)
        row = []
        for k in range(19):
            if k == 0:
                row.append((-w_out, cy, z_s - 0.022))
                continue
            if k == 18:
                row.append((w_out, cy, z_s - 0.022))
                continue
            u = -1.0 + 2.0 * (k - 1) / 16.0
            cx = u * w_out
            t_y = max(0.0, (cy - 0.108) / max(1e-4, CANOPY_WS_FOOT_Y - 0.108))
            center_z = 0.568 - 0.018 * t_y
            shoulder_drop = (abs(u) ** 1.75) * max(0.0, center_z - (z_s + 0.002))
            cz = center_z - shoulder_drop
            h_can, _, _, _ = canopy_bvh.ray_cast(Vector((cx, y_cl, 0.35)), Vector((0.0, 0.0, 1.0)), 1.0)
            if h_can is not None:
                cz = min(cz, h_can.z - 0.006)
            ft = fuselage_top_z(cx, y_cl, fuse_bvh)
            if ft is not None:
                cz = min(cz, ft - 0.009)
            cz = max(z_s - 0.004, cz)
            row.append((cx, cy, cz))
        cowl_rings.append(row)
    c.skin("Forward anti-glare cowl deck", cowl_rings, "frame", thickness=0.005, smooth=True)

    # CKP-06: Clean vertical panel edge backing (strictly z=0.256..0.540 behind panel edges,
    # NEVER an awkward triangular cheek plate dangling beside the pedals!)
    for side in (-1, 1):
        cheek_zs = [0.256, 0.340, 0.420, 0.484, 0.540]
        pxs = [0.278, 0.285, 0.282, 0.268, 0.220]
        c_rows = []
        for z_c, px in zip(cheek_zs, pxs):
            wx = max(px + 0.010, tub_wall_x(PANEL_Y, min(z_c, 0.48), inset=0.020))
            p_in = (side * px, PANEL_Y + 0.004, z_c)
            p_out = (side * wx, PANEL_Y + 0.004, z_c)
            c_rows.append([p_in, p_out] if side > 0 else [p_out, p_in])
        c.skin("Forward panel edge trim", c_rows, "paint", thickness=0.006, smooth=False)

    # CKP-07: Watertight Aft Radio Equipment Deck sealed cleanly up under the U-shaped rear glazing foot!
    # Eliminates aft U-foot hull backface leaks (12-l145-down-gaps.jpg)!
    foot = [p for p in rear_foot_curve() if p.x >= 0.0][::-1]

    def foot_at(y: float) -> tuple[float, float]:
        for a, b in zip(foot, foot[1:]):
            if a.y >= y >= b.y:
                t = (a.y - y) / max(a.y - b.y, 1e-6)
                return a.x + (b.x - a.x) * t, a.z + (b.z - a.z) * t
        return (foot[0].x, foot[0].z) if y > foot[0].y else (foot[-1].x, foot[-1].z)

    aft_ys = [-1.334 + i * (-0.675 - (-1.334)) / 24.0 for i in range(25)]
    aft_rings = []
    for ay in aft_ys:
        fx, fz = foot_at(ay)
        hw = max(0.006, fx + 0.006)
        row = []
        for k in range(11):
            if k == 0:
                row.append((-hw, ay, fz + 0.004))
            elif k == 10:
                row.append((hw, ay, fz + 0.004))
            else:
                u = -1.0 + 2.0 * (k - 1) / 8.0
                row.append((u * max(0.004, fx - 0.004), ay, fz - 0.008 + 0.006 * (1.0 - u * u)))
        aft_rings.append(row)
    c.skin("Aft radio equipment deck", aft_rings, "paint", thickness=0.006, smooth=True)

    # Welded KhMA Tubular-Steel Warren Truss along both sidewalls + clean 3D lower-sill metallic conduit pipes!
    # (NO loud orange/red/black wall stripes — CKP-06!)
    truss_ys = [-0.88, -0.60, -0.32, -0.04, 0.100]

    def truss_x(y: float, z: float) -> float:
        return min(0.312, tub_wall_x(y, z, inset=0.032))

    for side in (-1, 1):
        for z_lon, rad in ((0.415, 0.0110), (0.025, 0.0125)):
            pts = [(side * truss_x(y, z_lon), y, z_lon) for y in truss_ys]
            c.tube("Yak tubular longeron", pts, rad, "tubular", 3)
            for px, py, pz in pts:
                ox = side * (tub_wall_x(py, pz, inset=0.020) - 0.002)
                c.rod("Longeron wall bracket", (px, py, pz), (ox, py, pz), .0070, "paint", 10)

        for i, y_st in enumerate(truss_ys):
            x_hi = side * truss_x(y_st, 0.415)
            x_lo = side * truss_x(y_st, 0.025)
            c.rod("Yak vertical truss strut", (x_lo, y_st, 0.025), (x_hi, y_st, 0.415), .0095, "tubular", 12)
            if i < len(truss_ys) - 1:
                y_nx = truss_ys[i + 1]
                (z0, z1) = (0.025, 0.415) if i % 2 == 0 else (0.415, 0.025)
                c.rod("Yak diagonal truss", (side * truss_x(y_st, z0), y_st, z0),
                      (side * truss_x(y_nx, z1), y_nx, z1), .0085, "tubular", 12)

        # Authentic 3D lower-sill metallic steel/A-14 conduit pipes neatly clipped along lower truss
        for z_l, mat_l in ((0.088, "steel"), (0.112, "tubular")):
            pts_l = [(side * (tub_wall_x(yl, z_l, inset=0.028) - 0.002), yl, z_l) for yl in truss_ys]
            c.tube("Lower sill metallic conduit", pts_l, .0038, mat_l, 2)
            for yl in (-0.60, -0.32, -0.04):
                wx_c = tub_wall_x(yl, z_l, inset=0.024)
                c.rod("Conduit wall clip", (side * (wx_c - 0.012), yl, z_l), (side * (wx_c + 0.004), yl, z_l), .0042, "steel", 8)

    # CKP-07: Authentic Slim Bottom/Top-Clamped Beveled Green 64 mm Rear Bulletproof Glass!
    # (NO chunky black 4-sided picture frame blocking rearward sightline!)
    r_front = rear_armour_corners()
    c.pane("RearArmourPane", [tuple(p) for p in r_front])
    aft_n = (r_front[1] - r_front[0]).cross(r_front[3] - r_front[0]).normalized()
    if aft_n.y > 0:
        aft_n = -aft_n
    r_back = [p + aft_n * 0.036 for p in r_front]
    c.mesh("RearArmourEdge", [*[tuple(p) for p in r_front], *[tuple(p) for p in r_back]],
           [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "armour_edge", smooth=False)
    (bl, br, tr, tl) = r_front
    mid_b = (bl + br) * 0.5 + aft_n * 0.018
    mid_t = (tl + tr) * 0.5 + aft_n * 0.018
    clamp_parts = [
        # Bottom A-14 steel clamping shoe seated cleanly on Aft radio equipment deck
        c.box("Rear armour bottom shoe", tuple(mid_b - Vector((0, 0, .006))), ((br.x - bl.x) * 0.96, .048, .016), "paint", .003),
        # Twin sculpted lower clamp lugs
        c.box("Rear armour clamp L", (-0.110, mid_b.y, mid_b.z - .014), (.024, .054, .022), "paint", .002),
        c.box("Rear armour clamp R", (+0.110, mid_b.y, mid_b.z - .014), (.024, .054, .022), "paint", .002),
        # Slim curved top A-14 clamping bracket anchoring crown cleanly to Hood bow rear
        c.box("Rear armour top clamp", tuple(mid_t + Vector((0, 0, .006))), ((tr.x - tl.x) * 0.84, .046, .014), "paint", .003),
        c.rod("Rear armour crown strut L", (-0.075, mid_t.y, mid_t.z + .010), (-0.075, CANOPY_HOOD_REAR_Y, .830), .006, "tubular", 10),
        c.rod("Rear armour crown strut R", (+0.075, mid_t.y, mid_t.z + .010), (+0.075, CANOPY_HOOD_REAR_Y, .830), .006, "tubular", 10),
    ]
    join_meshes("Rear armour clamps", clamp_parts, c.group)

    # Modular floor, perforated pedals, loop spade stick, pleated seat & detailed rear RSI-4 bay!
    build_floor_pedals_stick_seat(c, fuse_bvh, tub_wall_x, truss_x, SEAT_ARMOUR_Y, ARMOUR_XZ, foot_at)


# ---------------------------------------------------------------------------
# Yak-9D 33-Seg A-14 Canopy Framing, Flush Windscreen, Mirror, Turnbuckles & Lock
# ---------------------------------------------------------------------------


def build_canopy(c: Yak9ShowcaseCockpit) -> None:
    def glass_inward(d: Vector) -> Vector:
        return Vector((-d.z, 0.0, d.x)).normalized()

    # 1. Flat 64 mm Armoured Windscreen (`ArmourPane`), exact match to build_yak9.py!
    arm_bl = Vector((-CANOPY_ARMOUR_BOT_X, CANOPY_WS_FOOT_Y, CANOPY_ARMOUR_BOT_Z))
    arm_br = Vector((+CANOPY_ARMOUR_BOT_X, CANOPY_WS_FOOT_Y, CANOPY_ARMOUR_BOT_Z))
    arm_tr = Vector((+CANOPY_ARMOUR_TOP_X, CANOPY_WS_BOW_Y, CANOPY_ARMOUR_TOP_Z))
    arm_tl = Vector((-CANOPY_ARMOUR_TOP_X, CANOPY_WS_BOW_Y, CANOPY_ARMOUR_TOP_Z))
    arm_corners = [arm_bl, arm_br, arm_tr, arm_tl]
    c.pane("ArmourPane", [tuple(p) for p in arm_corners])
    pane_n = (arm_br - arm_bl).cross(arm_tr - arm_bl).normalized()
    if pane_n.y > 0:
        pane_n = -pane_n

    arm_back = [tuple(p + pane_n * 0.020) for p in arm_corners]
    c.mesh("ArmourEdge", [*[tuple(p) for p in arm_corners], *arm_back],
           [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "armour_edge", smooth=False)

    # 2. Curved Side Quarter Panes (`QuarterPanes`)
    q_objs = []
    for sign, sfx in ((-1.0, "L"), (+1.0, "R")):
        n_v, n_h = 9, 6
        grid = []
        for ih in range(n_h):
            th = ih / (n_h - 1)
            sill_x = sign * (CANOPY_ARMOUR_BOT_X + (0.342 - CANOPY_ARMOUR_BOT_X) * (th ** 0.70))
            sill_y = CANOPY_WS_FOOT_Y + (CANOPY_WS_BOW_Y - CANOPY_WS_FOOT_Y) * th
            sill_z = CANOPY_ARMOUR_BOT_Z + (CANOPY_SILL_Z_MID - CANOPY_ARMOUR_BOT_Z) * (th ** 0.85)
            top_x, top_y, top_z = sign * CANOPY_ARMOUR_TOP_X, CANOPY_WS_BOW_Y, CANOPY_ARMOUR_TOP_Z
            col = []
            for iv in range(n_v):
                tv = iv / (n_v - 1)
                bulge = math.sin(math.pi * tv) * 0.024 * th
                px = sill_x + (top_x - sill_x) * (tv ** 1.25) + sign * bulge
                py = sill_y + (top_y - sill_y) * tv
                pz = sill_z + (top_z - sill_z) * tv
                col.append((px, py, pz))
            grid.append(col)
        q_objs.append(c.skin(f"Windscreen quarter {sfx}", grid, "glass", smooth=True))
    c.live.append(join_meshes("QuarterPanes", q_objs, c.group))

    # 3. Smooth 33-Seg Sliding Hood & One-Piece Rear Glazing (`HoodPane`)
    hood_ys = [CANOPY_WS_BOW_Y + (CANOPY_HOOD_REAR_Y - CANOPY_WS_BOW_Y) * k / 12.0 for k in range(13)]
    hood_rings = [[tuple(p) for p in canopy_arch_points(y, 33)] for y in hood_ys]
    tail_tip = rear_foot_curve()[len(rear_foot_curve()) // 2]
    glazing_rings = [*rear_rings(25), [tail_tip + Vector(((i - 12) * 1e-4, 0.0, 0.0)) for i in range(25)]]
    rear_rings_t = [[tuple(p) for p in ring] for ring in glazing_rings]
    c.live.append(join_meshes("HoodPane", [
        c.skin("Sliding hood glazing", hood_rings, "glass", smooth=True),
        c.skin("Rear canopy glazing", rear_rings_t, "glass", smooth=True),
    ], c.group))

    # 4. CKP-03: Smooth 33-Segment A-14 Steel-Grey Canopy Bows with Inner Lightening-Hole Flanges!
    def tee(flange: float, web: float, depth: float) -> list[tuple[float, float]]:
        f, w = flange * 0.5, web * 0.5
        return [
            (-f, 0.0005), (f, 0.0005), (f, 0.0026), (w + 0.0016, 0.0038),
            (w, depth - 0.0014), (w - 0.0014, depth), (-w + 0.0014, depth), (-w, depth - 0.0014),
            (-w - 0.0016, 0.0038), (-f, 0.0026),
        ]

    main_sec = tee(0.028, 0.012, 0.014)
    mid_sec = tee(0.022, 0.009, 0.011)
    sill_sec = tee(0.026, 0.013, 0.013)

    shadows = []
    for b_y, b_sec, b_name in (
        (CANOPY_WS_BOW_Y, main_sec, "Hood bow front"),
        (CANOPY_HOOD_REAR_Y, main_sec, "Hood bow rear"),
    ):
        pts = list(reversed(canopy_arch_points(b_y, 33)))
        # Gentle 2-pass shoulder fairing (< 1.2 mm shift) removing piecewise kink at |u|=0.40 while hugging glass!
        for _ in range(2):
            sm = [pts[0]]
            for i in range(1, len(pts) - 1):
                sm.append(pts[i] * 0.60 + (pts[i - 1] + pts[i + 1]) * 0.20)
            sm.append(pts[-1])
            pts = sm
        c.mitred_bar(b_name, pts, b_sec, glass_inward, "canopy")
        shadows.append(c.tube("Canopy bow shadow", [tuple(p) for p in pts], .0045, "canopy", 2))

    # Sill slide rails & aft U-foot collar
    hood_arch = [canopy_arch_points(y, 33) for y in hood_ys]
    for side_idx, s_sign, name_pfx in ((0, -1.0, "Sliding rail web L"), (32, +1.0, "Sliding rail web R")):
        inw = Vector((-s_sign, 0.0, 0.0))
        c.mitred_bar(name_pfx, [r[side_idx] for r in hood_arch], sill_sec, lambda _d, n=inw: n, "canopy")
    collar = [p + Vector((0.0, 0.0, 0.002)) for p in rear_foot_curve()]

    # Split aft U-collar cleanly at U-tip so each curved rail half stays strictly within frames_hug_glass depth!
    mid_c = len(collar) // 2

    def collar_inward(d: Vector) -> Vector:
        return Vector((-d.y, d.x, 0.0)).normalized()
    c.mitred_bar("Sliding rail web aft L", collar[:mid_c + 1], mid_sec, collar_inward, "canopy")
    c.mitred_bar("Sliding rail web aft R", collar[mid_c:], mid_sec, collar_inward, "canopy")

    # Windscreen quarter sill rails
    for sign, sfx in ((-1.0, "L"), (+1.0, "R")):
        q_sill = []
        for k in range(9):
            th = k / 8.0
            sx = sign * (CANOPY_ARMOUR_BOT_X + (0.342 - CANOPY_ARMOUR_BOT_X) * (th ** 0.70))
            sy = CANOPY_WS_FOOT_Y + (CANOPY_WS_BOW_Y - CANOPY_WS_FOOT_Y) * th
            sz = CANOPY_ARMOUR_BOT_Z + (CANOPY_SILL_Z_MID - CANOPY_ARMOUR_BOT_Z) * (th ** 0.85)
            q_sill.append(Vector((sx, sy, sz)))
        c.mitred_bar(f"Windscreen quarter sill {sfx}", q_sill, sill_sec,
                     lambda _d, s=sign: Vector((-s, 0.0, 0.0)), "canopy")

    # CKP-03: Flush Windscreen Frame sealing ArmourPane/QuarterPanes corner seam (0.00 deg2 see_through!)
    # while sitting cleanly flush beneath Hood bow front (ZERO boxy top overhang!)
    centre = sum(arm_corners, Vector()) / 4.0
    screen_sec = [
        (-0.015, 0.0005), (0.0025, 0.0005), (0.0025, 0.014), (0.0005, 0.0155),
        (-0.011, 0.0155), (-0.013, 0.014), (-0.013, 0.005), (-0.015, 0.0040),
    ]
    c.mitred_bar("Windscreen frame", arm_corners, screen_sec, lambda _d: pane_n, "canopy",
                 closed=True, outward_from=centre)
    shadows.append(c.tube("Windscreen shadow", [tuple(p) for p in arm_corners + [arm_corners[0]]], .0045, "canopy", 2))

    # CKP-03: Twin Upper Windscreen Corner Turnbuckle Tie-Rods (anchoring windscreen frame to front bow!)
    front_bow_pts = canopy_arch_points(CANOPY_WS_BOW_Y, 33)
    for sign, bow_idx, sfx in ((-1.0, 7, "L"), (+1.0, 25, "R")):
        p_top = Vector((sign * (CANOPY_ARMOUR_TOP_X - .008), CANOPY_WS_BOW_Y + .006, CANOPY_ARMOUR_TOP_Z - .016))
        p_shd = front_bow_pts[bow_idx] + Vector((-sign * .008, 0.0, -.004))
        tb_parts = [
            c.rod(f"Windscreen turnbuckle rod {sfx}", tuple(p_top), tuple(p_shd), .0030, "steel", 10),
            c.rod(f"Windscreen turnbuckle barrel {sfx}", tuple(p_top.lerp(p_shd, 0.36)), tuple(p_top.lerp(p_shd, 0.64)), .0052, "brass", 10),
            c.disk(f"Windscreen turnbuckle lug top {sfx}", tuple(p_top), .006, .005, "paint", 10, (0, 1, 0)),
            c.disk(f"Windscreen turnbuckle lug bot {sfx}", tuple(p_shd), .006, .005, "paint", 10, (0, 1, 0)),
        ]
        join_meshes(f"Windscreen turnbuckle {sfx}", tb_parts, c.group)

    # CKP-03: Compact Rectangular Overhead Rear-View Mirror (#1) anchored solidly into Front Bow Crown!
    mirror_parts = [
        c.box("Rear-view mirror housing", (0.0, CANOPY_WS_BOW_Y - .014, .824), (.084, .011, .024), "paint", .0025),
        c.box("Rear-view mirror glass", (0.0, CANOPY_WS_BOW_Y - .020, .824), (.076, .0025, .019), "mirror", .0006),
        c.rod("Mirror stalk L", (-.022, CANOPY_WS_BOW_Y, .852), (-.022, CANOPY_WS_BOW_Y - .014, .830), .0036, "steel", 8),
        c.rod("Mirror stalk R", (+.022, CANOPY_WS_BOW_Y, .852), (+.022, CANOPY_WS_BOW_Y - .014, .830), .0036, "steel", 8),
    ]
    join_meshes("Overhead rear-view mirror", mirror_parts, c.group)

    # CKP-03: Port Sliding Canopy Locking Ball Lever (yak9_1947_manual_canopy_lock_p012.jpg)
    lock_parts = [
        c.box("Canopy lock bracket", (-.326, -.058, .552), (.016, .036, .022), "paint", .002),
        c.rod("Canopy lock lever", (-.320, -.058, .552), (-.294, -.072, .572), .0042, "steel", 10),
        c.knob_sculpted("Canopy lock ball", -.290, -.074, .575, .0095, .0095, .0095, "black"),
    ]
    join_meshes("Canopy lock lever", lock_parts, c.group)

    c.live.append(join_meshes("CabinShadowCanopy", shadows, c.group))


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: Yak9ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    rings = []
    for y in (-1.24, -0.80, -0.40, -0.05, 0.23):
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
    rake_deg = math.degrees(math.atan2(CANOPY_WS_FOOT_Y - CANOPY_WS_BOW_Y, CANOPY_ARMOUR_TOP_Z - CANOPY_ARMOUR_BOT_Z))
    print(f"[yak9-cockpit] ArmourPane rake {rake_deg:.2f} deg from vertical")

    with tempfile.TemporaryDirectory(prefix="yak9_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "yak9_cockpit_atlas.png")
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
            for key in ("crinkle", "a14", "tubular", "frame", "wall", "rubber")
        }

        c = Yak9ShowcaseCockpit(atlas_path, surface_maps)
        build_tub_and_spaceframe(c, ext)
        build_canopy(c)
        build_panel_and_sight(c)
        build_sidewall_controls(c, ext, fuselage_outer_x)
        build_shadow_proxy(c, ext)
        c.export(output)


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_yak9_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/yak9/model/yak9_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/yak9/model/yak9_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
