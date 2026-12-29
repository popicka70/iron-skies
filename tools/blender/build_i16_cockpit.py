"""Build the showcase Polikarpov I-16 Type 24 ("Ishak") hero 3D open cockpit (Spec 0149).

Refitted directly to `i16_lod0.glb` exterior BVHs (`FuselageFront`, `FuselageCenter`,
`FuselageRear`, `Canopy`) with zero exterior hull penetration, zero floating parts, and
watertight aft headrest fairing & forward glare deck closure. 100% original geometry &
procedural textures (Protected ADR-0015).
"""

from __future__ import annotations

import argparse
import math
import subprocess
import sys
import tempfile
from pathlib import Path

_GEN_MAPS_MODE = "--gen-maps-dir" in sys.argv
sys.path.insert(0, str(Path(__file__).resolve().parent))

from i16_cockpit_panel import (  # noqa: E402
    ATLAS_CELL,
    ATLAS_COLS,
    ATLAS_SIZE,
    ATLAS_SLOTS,
    CARD_AUDIT_ID,
    I16_BEZEL_CODE,
    I16_PLACARDS,
    build_panel_and_sight,
    generate_i16_atlas,
)

if not _GEN_MAPS_MODE:
    import bmesh
    import bpy
    from mathutils import Matrix, Vector
    from mathutils.bvhtree import BVHTree

    from aircraft_common import (  # noqa: E402
        box,
        cylinder,
        cylinder_between,
        export_glb,
        image_material,
        join_cockpit_meshes,
        material,
        mesh_object,
        new_collection,
        reset_scene,
        tube_from_points,
    )
    from build_i16 import (  # noqa: E402
        WS_AFT_Y,
        WS_FOOT_Y,
        WS_MID_Y,
        interp_windscreen,
        windscreen_brow_seam,
        windscreen_ring,
    )
    from build_me262_cockpit import (  # noqa: E402
        rivet_polyline,
        tier2_instrument,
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
    from i16_cockpit_consoles import (  # noqa: E402
        build_consoles,
        build_floor_pedals_stick_and_seat,
    )


# ---------------------------------------------------------------------------
# Procedural 512x512 Seamless PBR Surface Maps (Authentic VVS A-14 / 4BO / Leather)
# ---------------------------------------------------------------------------


def generate_surface_maps(tmp_dir: Path) -> dict[str, tuple[str, str, str]]:
    """Synthesize seamless 512x512 procedural PBR maps for the I-16 Type 24 open cockpit."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(19410162)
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

    yy, _xx = np.mgrid[0:n, 0:n]

    # 1. VVS Fine Matte Black Crinkle-Enamel Instrument Panel (#1c1f22)
    crinkle_h = 0.55 * _tile_noise(192) + 0.30 * _tile_noise(96) + 0.15 * _tile_noise(32)
    crinkle_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_albedo[..., 0] = np.clip(27 + crinkle_h * 16, 14, 46)
    crinkle_albedo[..., 1] = np.clip(30 + crinkle_h * 16, 16, 50)
    crinkle_albedo[..., 2] = np.clip(33 + crinkle_h * 18, 18, 54)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.3)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(186 + crinkle_h * 26, 146, 232)
    crinkle_orm[..., 2] = 16

    # 2. VVS A-14 Weathered Steel Blue-Grey Monocoque Interior Shell (#626a6e — neutral, NOT cerulean!)
    wall_h = 0.30 * _tile_noise(128) + 0.45 * _tile_noise(32) + 0.25 * _tile_noise(12)
    wall_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    wall_albedo[..., 0] = np.clip(94 + wall_h * 18, 66, 122)
    wall_albedo[..., 1] = np.clip(104 + wall_h * 18, 76, 132)
    wall_albedo[..., 2] = np.clip(109 + wall_h * 18, 80, 138)
    wall_nrm = _height_to_normal(wall_h, 1.25)
    wall_orm = np.zeros((n, n, 3), dtype=np.uint8)
    wall_orm[..., 0] = 255
    wall_orm[..., 1] = np.clip(154 + wall_h * 26, 118, 204)
    wall_orm[..., 2] = 28

    # 3. VVS 4BO / AII Olive-Green Protective Enamel (#586e3e) for Floor Tunnel, Stick & Gear Winch
    olive_h = 0.30 * _tile_noise(128) + 0.45 * _tile_noise(36) + 0.25 * _tile_noise(14)
    olive_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    olive_albedo[..., 0] = np.clip(86 + olive_h * 18, 58, 118)
    olive_albedo[..., 1] = np.clip(108 + olive_h * 20, 76, 140)
    olive_albedo[..., 2] = np.clip(60 + olive_h * 14, 38, 86)
    olive_nrm = _height_to_normal(olive_h, 1.35)
    olive_orm = np.zeros((n, n, 3), dtype=np.uint8)
    olive_orm[..., 0] = 255
    olive_orm[..., 1] = np.clip(134 + olive_h * 26, 98, 184)
    olive_orm[..., 2] = 32

    # 4. VVS Satin Pale A-14 Windscreen Frame & Tubular Truss (#72828c)
    frame_h = 0.22 * _tile_noise(96) + 0.40 * _tile_noise(24)
    frame_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    frame_albedo[..., 0] = np.clip(112 + frame_h * 18, 82, 142)
    frame_albedo[..., 1] = np.clip(128 + frame_h * 18, 96, 158)
    frame_albedo[..., 2] = np.clip(138 + frame_h * 20, 104, 168)
    frame_nrm = _height_to_normal(frame_h, 1.10)
    frame_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frame_orm[..., 0] = 255
    frame_orm[..., 1] = np.clip(118 + frame_h * 24, 86, 164)
    frame_orm[..., 2] = 74

    # 5. Brushed Steel Hardware
    streak = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (16, 128)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    steel_h = 0.55 * streak + 0.35 * _tile_noise(128) + 0.10 * _tile_noise(24)
    steel_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    steel_albedo[..., 0] = np.clip(126 + steel_h * 32, 76, 172)
    steel_albedo[..., 1] = np.clip(130 + steel_h * 32, 80, 176)
    steel_albedo[..., 2] = np.clip(128 + steel_h * 32, 78, 174)
    steel_nrm = _height_to_normal(steel_h, 1.75)
    steel_orm = np.zeros((n, n, 3), dtype=np.uint8)
    steel_orm[..., 0] = 255
    steel_orm[..., 1] = np.clip(90 + steel_h * 34, 54, 144)
    steel_orm[..., 2] = 212

    # 6. Rich Stitched Chestnut-Brown Open-Cockpit Leather (#5d3620)
    lth_h = 0.50 * _tile_noise(96) + 0.35 * _tile_noise(40) + 0.15 * _tile_noise(16)
    lth_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    lth_albedo[..., 0] = np.clip(92 + lth_h * 26, 54, 128)
    lth_albedo[..., 1] = np.clip(54 + lth_h * 18, 30, 82)
    lth_albedo[..., 2] = np.clip(32 + lth_h * 12, 16, 52)
    lth_nrm = _height_to_normal(lth_h, 2.25)
    lth_orm = np.zeros((n, n, 3), dtype=np.uint8)
    lth_orm[..., 0] = 255
    lth_orm[..., 1] = np.clip(148 + lth_h * 26, 112, 198)
    lth_orm[..., 2] = 4

    # 7. Ribbed Vulcanized Rubber
    rib = 0.35 * np.sin(yy * (math.tau * 24.0 / n)).astype(np.float32)
    rub_h = rib + 0.45 * _tile_noise(128) + 0.20 * _tile_noise(48)
    rub_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    rub_albedo[..., 0] = np.clip(26 + rub_h * 10, 14, 42)
    rub_albedo[..., 1] = np.clip(28 + rub_h * 10, 16, 44)
    rub_albedo[..., 2] = np.clip(29 + rub_h * 10, 16, 46)
    rub_nrm = _height_to_normal(rub_h, 2.4)
    rub_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rub_orm[..., 0] = 255
    rub_orm[..., 1] = np.clip(212 + rub_h * 20, 180, 244)
    rub_orm[..., 2] = 4

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", crinkle_albedo, crinkle_nrm, crinkle_orm),
        ("wall", wall_albedo, wall_nrm, wall_orm),
        ("olive", olive_albedo, olive_nrm, olive_orm),
        ("frame", frame_albedo, frame_nrm, frame_orm),
        ("steel", steel_albedo, steel_nrm, steel_orm),
        ("leather", lth_albedo, lth_nrm, lth_orm),
        ("rubber", rub_albedo, rub_nrm, rub_orm),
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
# Exterior LOD0 BVH Extraction & Hull Conform Helpers
# ---------------------------------------------------------------------------


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import i16_lod0.glb once to extract exterior fuselage & windscreen BVHs."""
    reset_scene()
    result = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in result:
        raise RuntimeError(f"Could not import {exterior_path}: {result}")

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
        "canopy_bvh": make_bvh(("Canopy",)),
        "fuselage_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear")),
        "hull_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear", "Canopy")),
    }


def fuselage_outer_x(y: float, z: float, fuse_bvh: BVHTree) -> float:
    """Measure exact exterior half-width of the stubby barrel I-16 fuselage at (y, z)."""
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((1.2, y, z)), Vector((-1.0, 0.0, 0.0)), 1.5)
    if hit is not None and 0.06 < abs(hit.x) < 0.72:
        return abs(hit.x)
    loc, _, _, _ = fuse_bvh.find_nearest(Vector((0.45, y, z)))
    return min(0.54, abs(loc.x)) if loc is not None else 0.44


def fuselage_crown_z(x: float, y: float, fuse_bvh: BVHTree, fallback: float = 0.74) -> float:
    """Measure exterior dorsal spine / headrest crown z at (x, y)."""
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((x, y, 1.35)), Vector((0.0, 0.0, -1.0)), 1.5)
    if hit is not None and hit.z > 0.30:
        return hit.z
    return fallback


def fuselage_sill_point(y: float, fuse_bvh: BVHTree) -> tuple[float, float]:
    """Return (half_width, sill_z) of the open cockpit cutout lip at station y."""
    if WS_AFT_Y <= y <= WS_FOOT_Y:
        w, sz, _ = interp_windscreen(y)
        fx = fuselage_outer_x(y, sz - 0.02, fuse_bvh)
        return min(w, fx - 0.008), sz
    if y < WS_AFT_Y:
        # Measured FuselageCenter cutout rim (tracks drop-down side entry door dip at y=-1.29..-1.47!)
        rim_tbl = (
            (-1.085, 0.232, 0.528), (-1.200, 0.228, 0.506), (-1.264, 0.224, 0.501),
            (-1.295, 0.270, 0.466), (-1.385, 0.264, 0.470), (-1.445, 0.256, 0.499),
            (-1.505, 0.246, 0.540), (-1.545, 0.236, 0.572), (-1.660, 0.215, 0.560),
        )
        w, sz = rim_tbl[-1][1], rim_tbl[-1][2]
        for (y0, w0, z0), (y1, w1, z1) in zip(rim_tbl, rim_tbl[1:]):
            if y1 <= y <= y0:
                u = (y0 - y) / max(1e-6, y0 - y1)
                w, sz = w0 + (w1 - w0) * u, z0 + (z1 - z0) * u
                break
        fx = fuselage_outer_x(y, sz - 0.015, fuse_bvh)
        return min(w, fx - 0.006), sz
    return 0.16, 0.638


def _clamp_inside_hull(x: float, y: float, z: float, hull_bvh: BVHTree, margin: float = 0.013) -> tuple[float, float, float]:
    sx = 1.0 if x >= 0 else -1.0
    hx, _, _, _ = hull_bvh.ray_cast(Vector((sx * 1.4, y, z)), Vector((-sx, 0.0, 0.0)), 1.5)
    if hx is not None and abs(x) > abs(hx.x) - margin:
        x = sx * max(0.0, abs(hx.x) - margin)
    hb, hbn, _, _ = hull_bvh.ray_cast(Vector((x, y, -1.4)), Vector((0.0, 0.0, 1.0)), 2.2)
    if hb is not None and hbn is not None and hbn.z < -0.20 and z < hb.z + margin:
        z = hb.z + margin
    ht, htn, _, _ = hull_bvh.ray_cast(Vector((x, y, 1.4)), Vector((0.0, 0.0, -1.0)), 2.2)
    if ht is not None and htn is not None and htn.z > 0.20 and z > ht.z - margin:
        z = ht.z - margin
    return (x, y, z)


# ---------------------------------------------------------------------------
# Showcase I-16 Open Cockpit Builder Context
# ---------------------------------------------------------------------------


class I16ShowcaseCockpit:
    def __init__(self, atlas_path: str, surface_maps: dict[str, tuple[str, str, str]]):
        reset_scene()
        self.group = new_collection("HeroCockpit")
        self.live: list[bpy.types.Object] = []
        self.covers: list[bpy.types.Object] = []
        self.animated_specs: list[tuple[str, list[bpy.types.Object], tuple[float, float, float], str | None]] = []
        self.atlas_objects: set[bpy.types.Object] = set()
        self.cards = CardRegistry()
        self.slots = ATLAS_SLOTS

        crinkle_alb, crinkle_nrm, crinkle_orm = surface_maps["crinkle"]
        wall_alb, wall_nrm, wall_orm = surface_maps["wall"]
        olive_alb, olive_nrm, olive_orm = surface_maps["olive"]
        frame_alb, frame_nrm, frame_orm = surface_maps["frame"]
        steel_alb, steel_nrm, steel_orm = surface_maps["steel"]
        lth_alb, lth_nrm, lth_orm = surface_maps["leather"]
        rub_alb, rub_nrm, rub_orm = surface_maps["rubber"]

        panel_mat = image_material("I16PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.5, orm_path=crinkle_orm)
        wall_mat = image_material("I16A14Wall", wall_alb, wall_nrm, uv_scale=2.4, orm_path=wall_orm)
        olive_mat = image_material("I16Olive4BO", olive_alb, olive_nrm, uv_scale=2.6, orm_path=olive_orm)
        frame_mat = image_material("I16A14Frame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm)
        steel_mat = image_material("I16Steel", steel_alb, steel_nrm, uv_scale=4.0, orm_path=steel_orm)
        leather_mat = image_material("I16CoamingLeather", lth_alb, lth_nrm, uv_scale=3.8, orm_path=lth_orm)
        rubber_mat = image_material("I16Rubber", rub_alb, rub_nrm, uv_scale=6.0, orm_path=rub_orm)

        self.mat = {
            "panel": panel_mat,
            "paint": wall_mat,
            "floor": material("I16A14Floor", (.052, .058, .062), .68, .18),
            "olive": olive_mat,
            "frame": frame_mat,
            "flange": material("I16A14FrameFlange", (.088, .106, .118), .40, .28),
            "black": material("I16Bakelite", (.018, .019, .020), .38, .04),
            "bakelite_brown": material("I16BakeliteBrown", (.145, .062, .024), .30, .02),
            "steel": steel_mat,
            "alloy": material("I16Alloy", (.50, .53, .52), .28, .86),
            "zinc": material("I16Fasteners", (.28, .30, .28), .40, .68),
            "brass": material("I16Brass", (.38, .24, .075), .34, .82),
            "oxide": material("I16BrownPrimer", (.18, .055, .032), .48, .14),
            "tank_ochre": material("I16TankPrimer", (.105, .098, .062), .62, .14),
            "o2_blue": material("I16OxygenBlue", (.072, .255, .440), .40, .14),
            "green": material("I16GreenCode", (.048, .185, .060), .34, .06),
            "red": material("I16Red", (.44, .032, .020), .38, .05),
            "blue": material("I16Blue", (.042, .105, .165), .42, .16),
            "leather": leather_mat,
            "webbing": material("I16Webbing", (.29, .26, .17), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("I16Needle", (.82, .88, .74), .46, .04),
            "sight_glass": material("I16InclinometerGlass", (.58, .72, .68), .10, .0, alpha=.45, double_sided=True),
            "refl_edge": material("I16ReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "glass": material("CockpitGlass", (.55, .72, .67), .14, alpha=.09, double_sided=True),
            "dial": image_material("I16DialAtlas", atlas_path, roughness=.66, metallic=.04),
        }
        for key, mat in self.mat.items():
            if key in {"glass", "refl_edge", "sight_glass", "dial"}:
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
        obj = create_card(self.group, name, verts, faces, self.mat[mat_key])
        if kind is None:
            kind = (
                "needle" if name.startswith("Needle")
                else "rotor" if name in {"DirectionCard", "CompassCard"}
                else "card"
            )
        self.cards.add(obj, facing, kind)
        return obj

    def placard_uv_map(self, slot_key: str):
        spec = I16_PLACARDS.get(slot_key)
        if spec is None:
            return ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
        return placard_uv_corners(spec[2])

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

    def panel_plate(self, name: str, xz, y: float, depth: float, front_mat_key: str,
                    back_mat_key: str = "frame", edge: float = .0025):
        self.plate(f"{name} backing", xz, y + 0.0006, depth, back_mat_key, edge=edge)
        n = len(xz)
        verts = [(x, y, z) for x, z in xz]
        obj = create_card(self.group, name, verts, [tuple(range(n))], self.mat[front_mat_key])
        if obj.data.polygons[0].normal.y > 0:
            bm = bmesh.new()
            bm.from_mesh(obj.data)
            bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
            bm.to_mesh(obj.data)
            bm.free()
            obj.data.update()
        return obj

    def strip(self, name: str, a, b, width: float, depth: float, mat_key: str):
        a_v, b_v = Vector(a), Vector(b)
        obj = self.box(name, (a_v + b_v) / 2, (width, (b_v - a_v).length, depth), mat_key, min(width, depth) * .22)
        obj.rotation_mode = "QUATERNION"
        obj.rotation_quaternion = (b_v - a_v).to_track_quat("Y", "Z")
        return obj

    def swept_section(
        self,
        name: str,
        points,
        profile_2d,
        inward_fn,
        mat_key: str,
        split_deg: float = 28.0,
        flange_mat: str | None = None,
        flange_edges=(),
    ):
        pts = [Vector(p) for p in points]
        n_pts = len(pts)
        n_prof = len(profile_2d)
        verts = []
        prev_v = None
        for i, p in enumerate(pts):
            if i == 0:
                t = (pts[1] - pts[0]).normalized()
            elif i == n_pts - 1:
                t = (pts[-1] - pts[-2]).normalized()
            else:
                t = (pts[i + 1] - pts[i - 1]).normalized()
            raw_v = Vector(inward_fn(p)).normalized()
            v = raw_v - t * raw_v.dot(t)
            if v.length_squared < 1e-8:
                v = prev_v if prev_v is not None else Vector((0.0, 0.0, -1.0))
            else:
                v.normalize()
            if prev_v is not None and v.dot(prev_v) < 0.0:
                v = -v
            prev_v = v
            u = t.cross(v).normalized()
            v = u.cross(t).normalized()
            for pu, pv in profile_2d:
                verts.append(tuple(p + u * pu + v * pv))
        faces = [
            (i * n_prof + j, i * n_prof + (j + 1) % n_prof, (i + 1) * n_prof + (j + 1) % n_prof, (i + 1) * n_prof + j)
            for i in range(n_pts - 1)
            for j in range(n_prof)
        ]
        faces.append(tuple(range(n_prof - 1, -1, -1)))
        base_last = (n_pts - 1) * n_prof
        faces.append(tuple(base_last + j for j in range(n_prof)))
        obj = self.mesh(name, verts, faces, mat_key, smooth=True, split_deg=split_deg)
        if flange_mat is not None and flange_edges:
            obj.data.materials.append(self.mat[flange_mat])
            flange_set = set(flange_edges)
            n_strip = (n_pts - 1) * n_prof
            for idx, poly in enumerate(obj.data.polygons):
                if idx < n_strip and (idx % n_prof) in flange_set:
                    poly.material_index = 1
        return obj

    def screw(self, p, r: float = .0026, axis=(0, -1, 0), mat_key: str = "zinc"):
        self.disk("Screw head", p, r, .0018, mat_key, 10, axis)
        n = Vector(axis).normalized()
        along = n.cross(Vector((.825, .38, .32))).normalized()
        center = Vector(p) + n * .0010
        self.rod("Recessed slot", center - along * r * .60, center + along * r * .60, .00038, "black", 4)

    def rivet(self, name: str, p, normal, radius: float = .0019, mat_key: str = "zinc"):
        axis = Vector(normal).normalized()
        u = axis.cross(Vector((0, 1, 0)) if abs(axis.y) < .9 else Vector((1, 0, 0))).normalized()
        v = axis.cross(u)
        rings = [(1.0, 0.0), (.78, .35), (.32, .52)]
        n = 8
        verts = [
            Vector(p) + radius * (h * axis + rr * (math.cos(a) * u + math.sin(a) * v))
            for rr, h in rings for a in (math.tau * i / n for i in range(n))
        ]
        faces = [
            (i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
            for i in range(len(rings) - 1) for j in range(n)
        ] + [tuple((len(rings) - 1) * n + i for i in range(n))]
        return self.mesh(name, verts, faces, mat_key, smooth=True)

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
    def circle(r: float, y: float = 0.0, segments: int = 36):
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
        obj = self.card(name, corners, [(0, 1, 2, 3)], "dial")
        corner_uvs = self.placard_uv_map(slot_key)
        set_card_uvs(obj, lambda vi: self.uv(slot_key, *corner_uvs[vi]))
        self.atlas_objects.add(obj)
        return obj

    def placard_front(self, key: str, x: float, y: float, z: float, w: float, h: float, tilt_deg: float = 0.0):
        self.box(f"{key} backing", (x, y + .0018, z), (w + .003, .0028, h + .003), "black", .0006,
                 rotation=(math.radians(tilt_deg), 0, 0))
        ct, st = math.cos(math.radians(tilt_deg)), math.sin(math.radians(tilt_deg))
        hw, hh = w * 0.5, h * 0.5
        pts = [
            (x - hw, y + hh * st, z - hh * ct),
            (x + hw, y + hh * st, z - hh * ct),
            (x + hw, y - hh * st, z + hh * ct),
            (x - hw, y - hh * st, z + hh * ct),
        ]
        return self.badge(key, pts)

    def placard_side(self, key: str, x: float, y: float, z: float, len_y: float, h_z: float, side: int):
        self.box(f"{key} backing", (x + side * .0018, y, z), (.0028, len_y + .003, h_z + .003), "black", .0006)
        hy, hz = len_y * 0.5, h_z * 0.5
        if side < 0:
            pts = [(x, y - hy, z - hz), (x, y + hy, z - hz), (x, y + hy, z + hz), (x, y - hy, z + hz)]
        else:
            pts = [(x, y + hy, z - hz), (x, y - hy, z - hz), (x, y - hy, z + hz), (x, y + hy, z + hz)]
        return self.badge(key, pts)

    def pane(self, name: str, corners):
        obj = self.card(name, corners, [(0, 1, 2, 3)], "glass", facing="any", kind="pane")
        uv = obj.data.uv_layers.new().data
        for i, point in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
            uv[i].uv = point
        self.live.append(obj)
        return obj

    def face(self, name: str, xyz, r: float, tile: str | None = None):
        verts = self.circle(r)
        obj = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "frame")
        obj.location = xyz
        uv = obj.data.uv_layers.new().data
        for i, (x, _, z) in enumerate(verts):
            u, v = .5 + .5 * x / r, .5 + .5 * z / r
            uv[i].uv = self.uv(tile, u, v) if tile else (u, v)
        if tile:
            self.atlas_objects.add(obj)
        return obj

    def needle(self, name: str, xyz, r: float, width: float = .0015):
        outline = [(-width, -.22 * r), (width, -.22 * r), (width, .54 * r), (0, .93 * r), (-width, .54 * r)]
        obj = self.card(name, [(x, 0, z) for x, z in outline], [tuple(range(len(outline)))], "ink")
        obj.location = xyz
        self.live.append(obj)
        return obj

    def knob_sculpted(self, name: str, cx: float, cy: float, cz: float, rx: float, ry: float, rz: float, mat_key: str):
        n_u, n_v = 20, 10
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
                   tile: str | None = None, flange_mat: str = "black"):
        tier2_instrument(self, name, x, y, z, r, action, tile, flange_mat, .95,
                         I16_BEZEL_CODE.get(name), flange_frac=1.94, screw_r=.0018)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "I16DialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "I16DialAtlas") -> None:
        data = obj.data
        uv2 = data.uv_layers.get("ContactAO")
        if uv2 is None:
            return
        dial_idx = next((i for i, m in enumerate(data.materials) if m and m.name == atlas_mat_name), -1)
        col_attr = data.color_attributes.get("Color")
        if col_attr is None:
            col_attr = data.color_attributes.new(name="Color", type="BYTE_COLOR", domain="CORNER")
        uv2_data = uv2.data
        rgba = [1.0] * (len(data.loops) * 4)
        for poly in data.polygons:
            is_dial = poly.material_index == dial_idx
            for li in poly.loop_indices:
                ao = 1.0 if is_dial else max(0.46, min(1.0, uv2_data[li].uv[0] * 1.06))
                base = li * 4
                rgba[base] = ao
                rgba[base + 1] = ao
                rgba[base + 2] = ao
                rgba[base + 3] = 1.0
        col_attr.data.foreach_set("color", rgba)

    def export(self, output: Path, ext: dict | None = None) -> None:
        self.audit_cards()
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
        for node_name, parts, pivot, _ in self.animated_specs:
            pivot_vec = Vector(pivot)
            for part in parts:
                if part.matrix_world != Matrix.Identity(4):
                    part.data.transform(part.matrix_world)
                    part.matrix_world = Matrix.Identity(4)
                    part.data.update()
            joined = join_cockpit_meshes(node_name, parts, self.group)
            joined.data.name = node_name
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

        triangles = 0
        surfaces = 0
        for obj in self.group.objects:
            if obj.type != "MESH":
                continue
            obj.data.calc_loop_triangles()
            triangles += len(obj.data.loop_triangles)
            surfaces += len(obj.data.materials)
        print(f"I-16 cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Watertight A-14 Monocoque Tub, Glare Deck, Hinged Entry Doors & Headrest Arch
# ---------------------------------------------------------------------------


def build_tub_and_doors(c: I16ShowcaseCockpit, ext: dict) -> None:
    """Build watertight A-14 monocoque shell, sealed headrest dome, glare deck & hinged doors."""
    fuse_bvh = ext["fuselage_bvh"]
    hull_bvh = ext["hull_bvh"]

    # 1. Watertight VVS A-14 blue-grey monocoque cabin shell (`y in [-1.762, -0.715]`, strictly inside intrusion box!)
    y_aft = -1.762
    y_fwd = -0.715
    ys = [y_aft + i * (y_fwd - y_aft) / 36 for i in range(37)]

    def tub_half_ring(y: float) -> list[tuple[float, float, float]]:
        sx_sill, sz_sill = fuselage_sill_point(y, fuse_bvh)
        z_top = max(0.44, sz_sill - 0.008)
        if y < -1.48:
            # Rise smoothly behind the rear cockpit corner & headrest cheeks to seal cheek seam
            t_aft = min(1.0, (-1.48 - y) / 0.12)
            z_top = max(z_top, sz_sill + 0.065 * t_aft)
            z_top = min(z_top, 0.680)
        z_levels = [-0.28, -0.16, -0.02, 0.14, 0.28, 0.40, z_top]
        inset = 0.018 if (y < -1.72 or y > -0.75) else 0.015
        pts = [(0.0, y, -0.30)]
        for z in z_levels:
            ox = fuselage_outer_x(y, z, fuse_bvh)
            x = max(0.06, min(ox, sx_sill + 0.14, 0.355) - inset)
            if z >= 0.40 and y >= -1.50:
                x = min(x, sx_sill - 0.006)
            pts.append(_clamp_inside_hull(x, y, z, hull_bvh, margin=inset))
        return pts

    def tub_full_ring(y: float) -> list[tuple[float, float, float]]:
        sb = tub_half_ring(y)
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        return port + sb

    rings = [tub_full_ring(y) for y in ys]
    c.skin("I-16 A-14 monocoque cabin shell", rings, "paint", thickness=0.007, smooth=True)

    # 2. Forward M-63 firewall (`y=-0.722`) + subtle yellow-ochre curved fuselage fuel tank below panel!
    fwd_ring = tub_full_ring(-0.722)
    c.plate("Forward M-63 firewall", [(p[0] * 0.96, p[2] - 0.005) for p in fwd_ring], -0.722, .012, "paint", .002)
    # Iconic yellow-ochre lower forward fuselage fuel tank peeking cleanly below bell-arched panel chin
    tank_rings = []
    for ty in (-0.918, -0.860, -0.790, -0.730):
        row = []
        for k in range(13):
            u = -1.0 + 2.0 * k / 12.0
            tx = u * 0.255
            tz = 0.045 + 0.255 * (1.0 - 0.30 * u * u) if ty > -0.90 else 0.045 + 0.235 * (1.0 - 0.30 * u * u)
            row.append(_clamp_inside_hull(tx, ty, tz, hull_bvh, margin=0.022))
        tank_rings.append(row)
    c.skin("Forward ochre fuel tank", tank_rings, "tank_ochre", thickness=0.006, smooth=True)
    c.plate("Fuel tank aft face", [
        (-0.228, 0.040), (0.228, 0.040), (0.240, 0.225), (0.170, 0.295), (-0.170, 0.295), (-0.240, 0.225),
    ], -0.918, .010, "tank_ochre", .003)

    # 3. Full-height aft bulkheads & recessed headrest fairing inner liner (`y = -1.552..-1.762`, z <= 0.742)
    # Extends cheeks forward to y=-1.552 tucked directly behind the leather coaming rim to seal rear-corner
    # gaps (`08/10-gaps.jpg`) while staying strictly below exterior headrest skin (`margin=0.022`, z <= 0.742)!
    aft_dome_ys = [-1.762, -1.725, -1.688, -1.652, -1.618, -1.584, -1.552]
    aft_dome_rings = []
    n_ad = 49
    for ay in aft_dome_ys:
        sx_ext = fuselage_outer_x(ay, 0.52, fuse_bvh)
        crown_ext = fuselage_crown_z(0.0, ay, fuse_bvh, fallback=0.753)
        crown_cap = 0.752 if ay > -1.570 else 0.758
        crown_z = min(crown_cap, crown_ext - 0.022)
        half_w = min(sx_ext - 0.020, 0.335)
        z_base = 0.420
        row = []
        for k in range(n_ad):
            ang = math.pi * k / (n_ad - 1)
            ax = half_w * math.cos(ang)
            ext_z_here = fuselage_crown_z(ax, ay, fuse_bvh, fallback=z_base + (crown_z - z_base) * math.sin(ang))
            target_z = min(crown_z, max(z_base, ext_z_here - 0.026))
            if k in (0, n_ad - 1):
                target_z = z_base
            pt = _clamp_inside_hull(ax, ay, target_z, hull_bvh, margin=0.020)
            row.append((max(-0.338, min(0.338, pt[0])), ay, min(crown_cap, pt[2])))
        aft_dome_rings.append(row)
    c.skin("Aft headrest fairing inner shell", aft_dome_rings, "paint", thickness=0.005, smooth=True)

    # Seal rear turtledeck bulkhead (`y=-1.758`) and aft cockpit seat bulkhead (`y=-1.640`) safely inside crown
    def _bulkhead_poly(by: float, fallback_crown: float) -> list[tuple[float, float]]:
        ring = tub_full_ring(by)
        crown = min(0.740, fuselage_crown_z(0.0, by, fuse_bvh, fallback=fallback_crown) - 0.028)
        arch = []
        for k in range(1, 10):
            ang = math.pi * k / 10.0
            ax = 0.19 * math.cos(ang)
            az = 0.50 + (crown - 0.50) * math.sin(ang)
            pt = _clamp_inside_hull(ax, by, az, hull_bvh, margin=0.020)
            arch.append((pt[0], min(0.740, pt[2])))
        return [(p[0] * 0.96, p[2]) for p in ring] + arch

    c.plate("Rear turtledeck closure bulkhead", _bulkhead_poly(-1.758, 0.805), -1.758, .012, "paint", .002)
    c.plate("Aft cockpit bulkhead", _bulkhead_poly(-1.640, 0.815), -1.640, .014, "paint", .002)

    # 4. Watertight Forward Anti-Glare Cowl Deck (`y=-0.958..-0.708`, wrapped outer skirt sealing sill slits!)
    def _glare_deck_z(x_val: float, cy_val: float) -> float:
        sx_d, sz_d = fuselage_sill_point(cy_val, fuse_bvh)
        sx_f = max(0.14, min(fuselage_outer_x(cy_val, sz_d - 0.02, fuse_bvh) - 0.008, sx_d + 0.026))
        u_d = max(-1.0, min(1.0, x_val / max(1e-4, sx_f)))
        t_d = (cy_val - (-0.958)) / (-0.708 - (-0.958))
        zc_d = 0.604 * (1.0 - t_d) + 0.646 * t_d
        return (sz_d - 0.004 * (u_d ** 4)) + (zc_d - sz_d) * (max(0.0, 1.0 - u_d * u_d) ** 0.68)

    cowl_ys = [-0.958, -0.908, -0.858, -0.808, -0.758, -0.706]
    cowl_rings = []
    n_cx = 19
    for cy in cowl_ys:
        sx, sz = fuselage_sill_point(cy, fuse_bvh)
        t_aft_taper = max(0.0, min(1.0, (-0.908 - cy) / 0.050))
        extra_w = 0.026 * (1.0 - t_aft_taper) - 0.012 * t_aft_taper
        sx_full = max(0.14, min(fuselage_outer_x(cy, sz - 0.02, fuse_bvh) - 0.010, sx + extra_w))
        row = []
        # Outer downward sealing tuck on port side (seals forward windscreen sill magenta slit!)
        p_tuck_l = _clamp_inside_hull(-sx_full, cy, sz - 0.036, hull_bvh, margin=0.012)
        row.append((p_tuck_l[0], cy, sz - 0.036))
        for j in range(n_cx):
            u = -1.0 + 2.0 * j / (n_cx - 1)
            x = u * sx_full
            z_prof = _glare_deck_z(x, cy)
            pt = _clamp_inside_hull(x, cy, z_prof, hull_bvh, margin=0.010)
            row.append((pt[0], cy, max(pt[2], z_prof)))
        p_tuck_r = _clamp_inside_hull(+sx_full, cy, sz - 0.036, hull_bvh, margin=0.012)
        row.append((p_tuck_r[0], cy, sz - 0.036))
        cowl_rings.append(row)
    c.skin("Forward cowl glare deck", cowl_rings, "paint", thickness=0.007, smooth=True)

    # Strictly hull-clamped panel-to-sidewall vertical sealing webs (`y=-0.944`, ZERO exterior poke-through!)
    for side in (-1, 1):
        xo_lo = min(0.285, fuselage_outer_x(-0.944, 0.295, fuse_bvh) - 0.022)
        xo_md = min(0.260, fuselage_outer_x(-0.944, 0.420, fuse_bvh) - 0.022)
        xo_hi = min(0.220, fuselage_outer_x(-0.944, 0.515, fuse_bvh) - 0.024)
        c.plate(f"Panel side seal {'R' if side > 0 else 'L'}", [
            (side * 0.200, 0.295), (side * xo_lo, 0.295),
            (side * xo_md, 0.420), (side * xo_hi, 0.515), (side * 0.195, 0.515),
        ], -0.944, .012, "paint", .002)

    # Flush glare-deck-conformed oval ShKAS breech inspection hatches (ZERO jagged deck clipping!)
    for side in (-1, 1):
        bx, by = side * 0.105, -0.848
        bz = _glare_deck_z(bx, by)
        dz_dx = (_glare_deck_z(bx + 0.015, by) - _glare_deck_z(bx - 0.015, by)) / 0.030
        dz_dy = (_glare_deck_z(bx, by + 0.015) - _glare_deck_z(bx, by - 0.015)) / 0.030
        rot_e = (math.atan(dz_dy), -math.atan(dz_dx), 0.0)
        c.box(f"ShKAS deck plate {'R' if side > 0 else 'L'}", (bx, by, bz + .004), (.038, .054, .005), "frame", .002, rot_e)
        c.box(f"ShKAS breech slot {'R' if side > 0 else 'L'}", (bx, by, bz + .006), (.022, .038, .003), "black", .001, rot_e)

    # 5. Sleek Curved Transverse Monocoque Ring Frames (A-14 painted, NOT chunky wood pipes!)
    for r_idx, ty in enumerate((-1.58, -1.36, -1.14, -0.94, -0.78)):
        sx_sill, sz_sill = fuselage_sill_point(ty, fuse_bvh)
        for side in (-1, 1):
            f_pts = []
            for fz in (-0.21, -0.08, 0.08, 0.24, 0.37, max(0.42, sz_sill - 0.022)):
                ox = fuselage_outer_x(ty, fz, fuse_bvh)
                x = min(ox, sx_sill + 0.12, 0.345) - 0.020
                if fz >= 0.36:
                    x = min(x, sx_sill - 0.014)
                f_pts.append(_clamp_inside_hull(side * max(0.18, x), ty, fz, hull_bvh, margin=0.018))
            c.tube(f"{'Port' if side < 0 else 'Starboard'} ring frame {r_idx + 1}", f_pts, .0075, "frame", 3)

    # 6. Inner Cockpit Sill Ledges + Authentic Hinged Drop-Down Side Entry Doors (CKP-02/13)
    for side in (-1, 1):
        sname = "Port" if side < 0 else "Starboard"
        # Clean A-14 painted inner cockpit coaming lip running full opening length back into headrest cheeks
        sill_in, sill_out = [], []
        for y in ys[2:-2:2]:
            sx, sz = fuselage_sill_point(y, fuse_bvh)
            ox_lip = fuselage_outer_x(y, sz - 0.010, fuse_bvh)
            x_out = min(ox_lip - 0.010, sx + 0.016)
            sill_in.append(_clamp_inside_hull(side * (sx - 0.034), y, sz - 0.016, hull_bvh, margin=0.014))
            sill_out.append(_clamp_inside_hull(side * x_out, y, sz - 0.004, hull_bvh, margin=0.010))
        c.skin(f"{sname} cockpit sill ledge", [sill_in, sill_out] if side > 0 else [sill_out, sill_in], "frame", thickness=0.006, smooth=False)

        # Hinged drop-down entry door inner panel (`y in [-1.43, -1.09], z in [0.28, 0.515]`)
        # Seated tightly INSIDE the cabin shell (`|x| <= 0.305`) and tied solidly to ring frames & longerons!
        sx_mid, _ = fuselage_sill_point(-1.26, fuse_bvh)
        door_bot_x = min(fuselage_outer_x(-1.26, 0.286, fuse_bvh) - 0.024, sx_mid + 0.088, 0.305)
        door_top_x = min(fuselage_outer_x(-1.26, 0.460, fuse_bvh) - 0.020, sx_mid + 0.014, 0.242)
        door_mid_x = 0.5 * (door_bot_x + door_top_x)
        # Tapered inner aluminum door backing plate nestled cleanly below the dipped leather coaming rim
        c.box(f"{sname} entry door backing", (side * door_mid_x, -1.260, 0.368), (.014, .325, .172), "paint", .003, (0, side * math.radians(-16), 0))
        # Structural door hinge bracket arms anchoring cleanly into upper longeron & ring frame
        for hy in (-1.36, -1.14):
            c.rod(f"{sname} door hinge strap", (side * (door_bot_x - .006), hy, 0.286), (side * (door_bot_x - .022), hy, 0.345), .0055, "frame", 8)
        # Bottom horizontal piano hinge knuckle rod welded solidly to door backing & hinge straps
        c.rod(f"{sname} door piano hinge", (side * (door_bot_x - .004), -1.425, 0.286), (side * (door_bot_x - .004), -1.095, 0.286), .0055, "steel", 12)
        # Contoured chestnut-brown leather elbow bolster pad riveted inside the upper entry door
        c.box(f"{sname} entry door leather pad", (side * (door_top_x + .004), -1.260, 0.398), (.018, .305, .098), "leather", .008, (0, side * math.radians(-16), 0), smooth=True)
        for dy_r in (-1.39, -1.31, -1.22, -1.14):
            c.rivet(f"{sname} door trim rivet", (side * (door_top_x - .006), dy_r, 0.350), (-side, 0, 0), .0018, "alloy")
        # Compact brushed-steel door-latch pins tucked neatly onto upper forward door rail
        for ky in (-1.155, -1.115):
            c.rod(f"{sname} door latch stem", (side * (door_top_x + .004), ky, 0.450), (side * (door_top_x - .010), ky, 0.450), .0024, "steel", 8)
            c.knob_sculpted(f"{sname} door latch knob", side * (door_top_x - .012), ky, 0.450, .0046, .0046, .0046, "steel")

    # 7. Padded Stitched Chestnut-Brown Leather Coaming Rolls (Capped & Smoothly Continuous!)
    fwd_coam_pts = []
    for k in range(21):
        th = math.radians(-74.0 + 148.0 * k / 20.0)
        fx = 0.228 * math.sin(th)
        fz = 0.450 + 0.156 * math.cos(th)
        fy = -0.958 - 0.012 * (1.0 - abs(math.sin(th)))
        fwd_coam_pts.append(_clamp_inside_hull(fx, fy, fz, hull_bvh, margin=0.014))
    c.tube("Panel glare brow roll", fwd_coam_pts, .016, "leather", 4)
    for end_pt in (fwd_coam_pts[0], fwd_coam_pts[-1]):
        c.knob_sculpted("Fwd coaming end cap", end_pt[0], end_pt[1], end_pt[2], .0155, .0155, .0155, "leather")

    # Continuous padded leather rim wrapping EXACT FuselageCenter cockpit cutout & headrest arch (`y=-1.555`)!
    rear_coam_pts = []
    side_ys = [-1.085, -1.145, -1.205, -1.264, -1.295, -1.340, -1.385, -1.445, -1.500, -1.542]
    for cy in side_ys:
        sx, sz = fuselage_sill_point(cy, fuse_bvh)
        rear_coam_pts.append(_clamp_inside_hull(-(sx - 0.004), cy, sz + 0.001, hull_bvh, margin=0.006))
    for k in range(1, 44):
        ang = math.pi * k / 44.0
        cx = -0.232 * math.cos(ang)
        cy = -1.554 - 0.004 * math.sin(ang)
        cz = 0.566 + 0.194 * math.sin(ang)
        rear_coam_pts.append(_clamp_inside_hull(cx, cy, cz, hull_bvh, margin=0.005))
    for cy in reversed(side_ys):
        sx, sz = fuselage_sill_point(cy, fuse_bvh)
        rear_coam_pts.append(_clamp_inside_hull(+(sx - 0.004), cy, sz + 0.001, hull_bvh, margin=0.006))
    c.tube("Padded leather cockpit coaming rim", rear_coam_pts, .015, "leather", 4)
    for end_pt in (rear_coam_pts[0], rear_coam_pts[-1]):
        c.knob_sculpted("Rear coaming end cap", end_pt[0], end_pt[1], end_pt[2], .0145, .0145, .0145, "leather")


# ---------------------------------------------------------------------------
# Single Smooth Horseshoe Curved Open-Cockpit Windscreen (CKP-03 / CKP-13)
# ---------------------------------------------------------------------------


def build_open_windscreen(c: I16ShowcaseCockpit, ext: dict) -> dict:
    """Build smooth horseshoe acrylic windscreen (`ArmourPane` + `HoodPane`) & slender riveted frames."""
    inset = -0.0022
    canopy_bvh = ext["canopy_bvh"]

    def _snap_ring(yy: float, n_pts: int = 33, offset_m: float = 0.0024) -> list[tuple[float, float, float]]:
        raw = windscreen_ring(yy, count=n_pts, inflate=inset, flatten_front=False)
        ctr = Vector((0.0, yy, 0.54))
        out = []
        for pt in raw:
            loc, _, _, _ = canopy_bvh.find_nearest(Vector(pt))
            if loc is not None:
                rad = loc - ctr
                if rad.length > 0.02:
                    out.append(tuple(ctr + rad * ((rad.length - offset_m) / rad.length)))
                    continue
            out.append(pt)
        return out

    # 1. Forward curved horseshoe windscreen bay (`ArmourPane`: y in [WS_MID_Y, WS_FOOT_Y], 65-seg smooth!)
    n_arch = 65
    fwd_ys = [WS_MID_Y + i * (WS_FOOT_Y - WS_MID_Y) / 10.0 for i in range(11)]
    fwd_rings = [_snap_ring(yy, n_arch, 0.0024) for yy in fwd_ys]
    armour_obj = c.skin("ArmourPane", fwd_rings, "glass", smooth=True)
    # Verify outward normal points forward (+Y) so measure_windscreen_geometry.py fits pane cleanly
    bm_a = bmesh.new()
    bm_a.from_mesh(armour_obj.data)
    avg_ny = sum(f.normal.y for f in bm_a.faces) / max(1, len(bm_a.faces))
    if avg_ny < 0.0:
        bmesh.ops.reverse_faces(bm_a, faces=bm_a.faces[:])
        bm_a.to_mesh(armour_obj.data)
        armour_obj.data.update()
    bm_a.free()
    c.live.append(armour_obj)

    # 2. Aft curved horseshoe slipstream visor cap (`HoodPane`: y in [WS_AFT_Y, WS_MID_Y], OPEN behind!)
    aft_ys = [WS_AFT_Y + i * (WS_MID_Y - WS_AFT_Y) / 8.0 for i in range(9)]
    aft_rings = [_snap_ring(yy, n_arch, 0.0026) for yy in aft_ys]
    hood_obj = c.skin("HoodPane", aft_rings, "glass", smooth=True)
    c.live.append(hood_obj)

    # 3. Slender Riveted Satin Pale-A-14 Windscreen Arches & Sills (`bar_ends = 0`, smooth 65-seg arches!)
    bow_prof = [
        (-0.0065, 0.000), (0.0065, 0.000),
        (0.0072, 0.0025), (0.0062, 0.0085),
        (0.0038, 0.0110), (-0.0038, 0.0110),
        (-0.0062, 0.0085), (-0.0072, 0.0025),
    ]
    light_prof = [(u * 0.85, v * 0.85) for u, v in bow_prof]

    def _snap_pts(raw_pts, offset_m: float = 0.0020) -> list[tuple[float, float, float]]:
        out = []
        for pt in raw_pts:
            ctr = Vector((0.0, pt[1], 0.54))
            loc, _, _, _ = canopy_bvh.find_nearest(Vector(pt))
            if loc is not None:
                rad = loc - ctr
                if rad.length > 0.02:
                    out.append(tuple(ctr + rad * ((rad.length - offset_m) / rad.length)))
                    continue
            out.append(pt)
        return out

    foot_bow = _snap_ring(WS_FOOT_Y, 33, 0.0020)
    brow_seam = _snap_pts(windscreen_brow_seam(count=n_arch, inflate=inset), 0.0020)
    aft_bow = _snap_ring(WS_AFT_Y, n_arch, 0.0020)

    shadows = []
    for name, bow, prof, bow_y, rv_step in (
        ("Inner Foot", foot_bow, light_prof, WS_FOOT_Y, 3),
        ("Inner Windscreen", brow_seam, light_prof, WS_MID_Y, 5),
        ("Inner AftBow", aft_bow, bow_prof, WS_AFT_Y, 5),
    ):
        ctr = Vector((0.0, bow_y, 0.45))
        c.swept_section(
            name, bow, prof, lambda p, cc=ctr: (cc - p).normalized(),
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5),
        )
        shadows.append(c.tube(f"{name} shadow", bow, .0045, "frame", 3))
        lift = .0110 if prof is bow_prof else .0110 * .85
        rivet_polyline(c, f"{name} rivet", bow, lambda p, cc=ctr: (cc - p).normalized(), lift, every=rv_step, radius=.0013, skip_ends=3)

    # Port & starboard windscreen sill channels with deep downward lip sealing glare deck (`bar_ends = 0`!)
    sill_prof = [
        (-0.0065, 0.000), (0.0065, 0.000),
        (0.0072, 0.0030), (0.0062, 0.0145),
        (0.0038, 0.0185), (-0.0038, 0.0185),
        (-0.0062, 0.0145), (-0.0072, 0.0030),
    ]
    for side in (-1, 1):
        sfx = "R" if side > 0 else "L"
        s_pts = []
        for k in range(13):
            sy = WS_AFT_Y + k * (WS_FOOT_Y - WS_AFT_Y) / 12.0
            ring = _snap_ring(sy, n_arch, 0.0020)
            s_pts.append(ring[0] if side > 0 else ring[-1])
        c.swept_section(
            f"Inner WindscreenSill{sfx}", s_pts, sill_prof,
            lambda _p, s=side: Vector((-s * 0.72, 0.0, -0.69)).normalized(),
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5),
        )
        shadows.append(c.tube(f"WindscreenSill{sfx} shadow", s_pts, .0042, "frame", 2))

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))
    p_bot = Vector(foot_bow[len(foot_bow) // 2])
    p_top = Vector(brow_seam[len(brow_seam) // 2])
    v_up = (p_top - p_bot).normalized()
    pane_n = Vector((0.0, v_up.z, -v_up.y)).normalized()
    if pane_n.y < 0:
        pane_n = -pane_n
    rake_deg = math.degrees(math.atan2(pane_n.z, pane_n.y))
    return {"windscreen_rake_deg": round(rake_deg, 2), "windscreen_normal": [round(v, 4) for v in pane_n]}


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: I16ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    rings = []
    for y in (-1.76, -1.58, -1.38, -1.14, -0.94, -0.72):
        sx, sz = fuselage_sill_point(y, fuse_bvh)
        ox = min(fuselage_outer_x(y, sz, fuse_bvh), sx + 0.03) - 0.016
        ox_mid = fuselage_outer_x(y, 0.12, fuse_bvh) - 0.016
        rings.append([
            (ox, y, sz), (ox_mid, y, 0.12), (ox_mid * 0.65, y, -0.24),
            (-ox_mid * 0.65, y, -0.24), (-ox_mid, y, 0.12), (-ox, y, sz),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [
        (-.082, 0.228), (.082, 0.228), (.236, 0.340), (.225, 0.450), (.110, 0.562), (-.110, 0.562), (-.225, 0.450), (-.236, 0.340),
    ], -0.938, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-.200, 0.150), (.200, 0.150), (.168, 0.440), (.112, 0.680), (-.112, 0.680), (-.168, 0.440),
    ], -1.585, .012, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="i16_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "i16_cockpit_atlas.png")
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
            for key in ("crinkle", "wall", "olive", "frame", "steel", "leather", "rubber")
        }

        c = I16ShowcaseCockpit(atlas_path, surface_maps)
        build_tub_and_doors(c, ext)
        build_floor_pedals_stick_and_seat(c, ext, _clamp_inside_hull, fuselage_outer_x)
        ws_info = build_open_windscreen(c, ext)
        build_panel_and_sight(c, ext)
        build_consoles(c, ext, _clamp_inside_hull, fuselage_outer_x)
        build_shadow_proxy(c, ext)
        c.export(output, ext)
        print(f"[i16-cockpit] windscreen={ws_info}")


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_i16_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path, default=Path("game/assets/aircraft/i16/model/i16_lod0.glb"))
    parser.add_argument("--output", type=Path, default=Path("game/assets/aircraft/i16/model/i16_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
