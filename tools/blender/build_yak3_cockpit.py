"""Build the authentic 1944 Yakovlev Yak-3 hero 3D cockpit (Spec 0151).

Refitted directly to `yak3_lod0.glb` exterior BVHs with zero exterior hull penetration,
zero floating parts, and zero invented Western console clutter: weathered matte A-14 tub,
sealed canopy sills & full-length aft turtledeck shelf, 30KhGSA trusses, twin diamond-tread
foot troughs, clean smoothed windscreen arch w/ lightening holes & flush 64 mm ArmourPane
(51.0 deg, W=1.000), overhead mirror & upper-right red jettison ball, modular winged panel
(`yak3_cockpit_panel.py`), sidewalls/seat/transparent rear glass (`yak3_cockpit_consoles.py`),
curved single-grip stick & buckled ribbed pedals. 100% original geometry (Protected ADR-0015).
"""

from __future__ import annotations

import argparse
import math
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from yak3_cockpit_atlas import (  # noqa: E402
    ATLAS_COLS, ATLAS_CELL, ATLAS_SIZE, ATLAS_SLOTS, CARD_AUDIT_ID, COCKPIT_DY,
    YAK3_BEZEL_CODE, YAK3_PLACARDS, generate_surface_maps, generate_yak3_atlas,
)

_GEN_MAPS_MODE = "--gen-maps-dir" in sys.argv
if not _GEN_MAPS_MODE:
    import bmesh
    import bpy
    from mathutils import Matrix, Vector
    from mathutils.bvhtree import BVHTree

    from aircraft_common import (  # noqa: E402
        box, cylinder, cylinder_between, export_glb, image_material, join_cockpit_meshes,
        material, mesh_object, new_collection, reset_scene, tube_from_points,
    )
    from build_me262_cockpit import rivet_polyline, tier2_instrument  # noqa: E402
    from build_spitfire_cockpit import bake_contact_ao  # noqa: E402
    from cockpit_card_audit import (  # noqa: E402
        CardRegistry, audit_cards, create_card, pilot_eye_blender,
        placard_uv_corners, set_card_uvs, unregistered_atlas_objects,
    )
    from yak3_cockpit_consoles import build_consoles, build_rear_seat_and_armour_glass  # noqa: E402
    from yak3_cockpit_panel import build_panel_and_sight  # noqa: E402


# ---------------------------------------------------------------------------
# Exterior LOD0 BVH Extraction & Hull Conform Helpers
# ---------------------------------------------------------------------------


def cockpit_eye() -> Vector:
    """Pilot eye in the cockpit frame."""
    return pilot_eye_blender(CARD_AUDIT_ID) - Vector((0.0, COCKPIT_DY, 0.0))


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import yak3_lod0.glb once to extract exterior fuselage & canopy BVHs."""
    reset_scene()
    result = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in result:
        raise RuntimeError(f"Could not import {exterior_path}: {result}")

    def make_bvh(names: tuple[str, ...]) -> BVHTree:
        verts, tris, off = [], [], 0
        for n in names:
            o = bpy.data.objects.get(n)
            if o is None or o.type != "MESH":
                continue
            o.data.calc_loop_triangles()
            mw = o.matrix_world
            verts.extend(mw @ v.co - Vector((0.0, COCKPIT_DY, 0.0)) for v in o.data.vertices)
            tris.extend(
                (t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off)
                for t in o.data.loop_triangles
            )
            off += len(o.data.vertices)
        return BVHTree.FromPolygons(verts, tris, all_triangles=True)

    return {
        "windscreen_bvh": make_bvh(("Canopy",)),
        "hood_bvh": make_bvh(("CanopyHoodGlass", "RearCanopyGlass")),
        "canopy_bvh": make_bvh(("Canopy", "CanopyHoodGlass", "RearCanopyGlass")),
        "fuselage_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear")),
        "hull_bvh": make_bvh((
            "FuselageFront", "FuselageCenter", "FuselageRear",
            "Canopy", "CanopyHoodGlass", "RearCanopyGlass",
        )),
    }


def snap_to_bvh(pt, bvh: BVHTree) -> Vector:
    loc, _, _, _ = bvh.find_nearest(Vector(pt))
    return Vector(loc) if loc is not None else Vector(pt)


def fuselage_outer_x(y: float, z: float, fuse_bvh: BVHTree) -> float:
    """Measure exact exterior half-width of Yak-3 fuselage at (y, z)."""
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((1.2, y, z)), Vector((-1.0, 0.0, 0.0)), 1.5)
    if hit is not None and 0.05 < abs(hit.x) < 0.65:
        return abs(hit.x)
    loc, _, _, _ = fuse_bvh.find_nearest(Vector((0.40, y, z)))
    return min(0.48, abs(loc.x)) if loc is not None else 0.40


def canopy_sill_point(y: float, canopy_bvh: BVHTree, fuse_bvh: BVHTree) -> tuple[float, float]:
    """Return exact exterior sill (x > 0, z) where the Yak-3 canopy meets the fuselage."""
    best_x, best_z = 0.33, 0.42
    for k in range(55):
        z = 0.64 - k * 0.005
        h, _, _, _ = canopy_bvh.ray_cast(Vector((0.9, y, z)), Vector((-1.0, 0.0, 0.0)), 1.0)
        if h is not None and abs(h.x) > 0.05:
            best_x, best_z = abs(h.x), z
    fx = fuselage_outer_x(y, best_z - 0.02, fuse_bvh)
    return min(best_x, fx - 0.004), best_z


def sample_canopy_ring(
    y: float,
    bvh: BVHTree,
    sill_z: float,
    sill_x: float,
    count: int = 41,
    inset: float = 0.004,
) -> list[tuple[float, float, float]]:
    """Sample symmetric starboard-to-port Yak-3 bubble canopy cross-section on *bvh* at *y*."""
    origin = Vector((0.0, y, sill_z))
    ring: list[Vector] = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        if i == 0 or i == count - 1:
            sx_dir = 1.0 if i == 0 else -1.0
            base_snap = snap_to_bvh((sx_dir * sill_x, y, sill_z + 0.004), bvh)
            base_snap = Vector((sx_dir * abs(base_snap.x), y, base_snap.z))
            c_off = base_snap - origin
            if c_off.length > inset * 2.0:
                base_snap = origin + c_off * ((c_off.length - inset) / c_off.length)
            ring.append(base_snap)
            continue
        direction = Vector((math.cos(theta), 0.0, math.sin(theta))).normalized()
        hit, _, _, _ = bvh.ray_cast(origin, direction, 1.0)
        if hit is not None:
            p = Vector((hit.x, y, hit.z))
        else:
            p = snap_to_bvh(origin + direction * 0.35, bvh)
            p = Vector((p.x, y, p.z))
        radial = p - origin
        if radial.length > inset * 2.0:
            p = origin + radial * ((radial.length - inset) / radial.length)
        ring.append(p)

    half = count // 2
    sym: list[tuple[float, float, float]] = [(0.0, 0.0, 0.0)] * count
    for i in range(half):
        a, b = ring[i], ring[count - 1 - i]
        x = 0.5 * (abs(a.x) + abs(b.x))
        z = 0.5 * (a.z + b.z)
        sym[i] = (x, y, z)
        sym[count - 1 - i] = (-x, y, z)
    sym[half] = (0.0, y, ring[half].z)
    return sym


def _smooth_curve(pts: list[tuple[float, float, float]], passes: int = 3) -> list[tuple[float, float, float]]:
    """Laplacian-smooth interior polyline vertices (endpoints fixed) to eliminate canopy bow/sill facets (R1-09)."""
    cur = [Vector(p) for p in pts]
    for _ in range(passes):
        nxt = [cur[0]]
        for i in range(1, len(cur) - 1):
            nxt.append(cur[i] * 0.50 + (cur[i - 1] + cur[i + 1]) * 0.25)
        nxt.append(cur[-1])
        cur = nxt
    return [tuple(p) for p in cur]


def _clamp_inside_hull(x: float, y: float, z: float, hull_bvh: BVHTree, margin: float = 0.010) -> tuple[float, float, float]:
    sx = 1.0 if x >= 0 else -1.0
    hx, _, _, _ = hull_bvh.ray_cast(Vector((sx * 1.4, y, z)), Vector((-sx, 0.0, 0.0)), 1.5)
    if hx is not None and abs(x) > abs(hx.x) - margin:
        x = sx * max(0.0, abs(hx.x) - margin)
    ht, _, _, _ = hull_bvh.ray_cast(Vector((x, y, 1.4)), Vector((0.0, 0.0, -1.0)), 2.2)
    if ht is not None and ht.z > 0.25 and z > ht.z - margin:
        z = ht.z - margin
    hb, hbn, _, _ = hull_bvh.ray_cast(Vector((x, y, -1.4)), Vector((0.0, 0.0, 1.0)), 2.2)
    if hb is not None and hbn is not None and hbn.z < -0.20 and z < hb.z + margin:
        z = hb.z + margin
    return (x, y, z)


# ---------------------------------------------------------------------------
# Showcase Yak-3 Cockpit Builder Context
# ---------------------------------------------------------------------------


class Yak3ShowcaseCockpit:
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
        metal_alb, metal_nrm, metal_orm = surface_maps["metal"]
        frame_alb, frame_nrm, frame_orm = surface_maps["frame"]
        steel_alb, steel_nrm, steel_orm = surface_maps["steel"]
        rub_alb, rub_nrm, rub_orm = surface_maps["rubber"]
        trd_alb, trd_nrm, trd_orm = surface_maps["tread"]

        panel_mat = image_material("Yak3PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        blind_mat = image_material("Yak3BlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.8, orm_path=crinkle_orm)
        tub_mat = image_material("Yak3A14Tub", metal_alb, metal_nrm, uv_scale=2.4, orm_path=metal_orm)
        frame_mat = image_material("Yak3A14Frame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm)
        steel_mat = image_material("Yak3Steel", steel_alb, steel_nrm, uv_scale=4.0, orm_path=steel_orm)
        rubber_mat = image_material("Yak3Rubber", rub_alb, rub_nrm, uv_scale=6.0, orm_path=rub_orm)
        tread_mat = image_material("Yak3FootTread", trd_alb, trd_nrm, uv_scale=5.0, orm_path=trd_orm)

        self.mat = {
            "panel": panel_mat,
            "blind": blind_mat,
            "paint": tub_mat,
            "frame": frame_mat,
            "flange": material("Yak3A14FrameFlange", (.115, .138, .154), .48, .20),
            "black": material("Yak3Bakelite", (.018, .019, .020), .38, .03),
            "steel": steel_mat,
            "tread": tread_mat,
            "alloy": material("Yak3Alloy", (.48, .50, .49), .34, .82),
            "zinc": material("Yak3Fasteners", (.30, .32, .30), .42, .66),
            "brass": material("Yak3Brass", (.40, .26, .085), .36, .80),
            "oxide": material("Yak3BrownPrimer", (.165, .072, .046), .54, .18),
            "olive": material("Yak3Olive4BO", (.108, .142, .072), .52, .12),
            "green": material("Yak3GreenCode", (.055, .175, .065), .44, .10),
            "red": material("Yak3Red", (.52, .035, .022), .38, .05),
            "yellow": material("Yak3Yellow", (.74, .50, .035), .44, .03),
            "cyan": material("Yak3OxygenCyan", (.135, .335, .445), .44, .14),
            "dark_leather": material("Yak3CharcoalCushion", (.034, .036, .040), .80, .0),
            "leather": material("Yak3Leather", (.165, .086, .036), .68, .0),
            "webbing": material("Yak3Webbing", (.24, .22, .16), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("Yak3Needle", (.84, .88, .76), .48, .04),
            "mirror": material("Yak3MirrorGlass", (.74, .78, .80), .05, .96),
            "sight_glass": material("Yak3InclinometerGlass", (.58, .72, .68), .10, .0, alpha=.45, double_sided=True),
            "armour_edge": material("Yak3ArmourEdge", (.06, .28, .17), .10, .0, alpha=.64, double_sided=True),
            "refl_edge": material("Yak3ReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "glass": material("CockpitGlass", (.55, .72, .67), .16, alpha=.10, double_sided=True),
            "dial": image_material("Yak3DialAtlas", atlas_path, roughness=.66, metallic=.04),
        }
        for key, mat in self.mat.items():
            if key in {"glass", "armour_edge", "refl_edge", "sight_glass", "dial", "mirror"}:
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
            kind = (
                "needle" if name.startswith("Needle")
                else "rotor" if name in {"DirectionCard", "CompassCard"}
                else "card"
            )
        self.cards.add(o, facing, kind)
        return o

    def placard_uv_map(self, slot_key: str):
        spec = YAK3_PLACARDS.get(slot_key)
        if spec is None:
            return ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
        return placard_uv_corners(spec[2])

    def audit_cards(self) -> None:
        stray = unregistered_atlas_objects(self.group, self.cards, [self.mat["dial"]])
        if stray:
            raise RuntimeError("atlas cards built outside card(): " + ", ".join(o.name for o in stray))
        audit_cards(self.cards, cockpit_eye(), CARD_AUDIT_ID)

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

    def panel_plate(self, name: str, xz, y: float, depth: float, front_mat_key: str,
                    back_mat_key: str = "frame", edge: float = .0025):
        """Beveled structural backing slab + single-sided front fascia facing -Y."""
        self.plate(f"{name} backing", xz, y + 0.0006, depth, back_mat_key, edge=edge)
        n = len(xz)
        verts = [(x, y, z) for x, z in xz]
        o = create_card(self.group, name, verts, [tuple(range(n))], self.mat[front_mat_key])
        if o.data.polygons[0].normal.y > 0:
            bm = bmesh.new()
            bm.from_mesh(o.data)
            bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
            bm.to_mesh(o.data)
            bm.free()
            o.data.update()
        return o

    def strip(self, name: str, a, b, width: float, depth: float, mat_key: str):
        a_v, b_v = Vector(a), Vector(b)
        o = self.box(name, (a_v + b_v) / 2, (width, (b_v - a_v).length, depth), mat_key, min(width, depth) * .22)
        o.rotation_mode = "QUATERNION"
        o.rotation_quaternion = (b_v - a_v).to_track_quat("Y", "Z")
        return o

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
        o = self.mesh(name, verts, faces, mat_key, smooth=True, split_deg=split_deg)
        if flange_mat is not None and flange_edges:
            o.data.materials.append(self.mat[flange_mat])
            flange_set = set(flange_edges)
            n_strip = (n_pts - 1) * n_prof
            for idx, poly in enumerate(o.data.polygons):
                if idx < n_strip and (idx % n_prof) in flange_set:
                    poly.material_index = 1
        return o

    def screw(self, p, r: float = .0030, axis=(0, -1, 0), mat_key: str = "zinc"):
        self.disk("Screw head", p, r, .0022, mat_key, 10, axis)
        n = Vector(axis).normalized()
        along = n.cross(Vector((.825, .38, .32))).normalized()
        center = Vector(p) + n * .0012
        self.rod("Recessed slot", center - along * r * .62, center + along * r * .62, .00040, "black", 4)

    def rivet(self, name: str, p, normal, radius: float = .0022, mat_key: str = "zinc"):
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
        o = self.card(name, corners, [(0, 1, 2, 3)], "dial")
        corner_uvs = self.placard_uv_map(slot_key)
        set_card_uvs(o, lambda vi: self.uv(slot_key, *corner_uvs[vi]))
        self.atlas_objects.add(o)
        return o

    def placard_front(self, key: str, x: float, y: float, z: float, w: float, h: float, tilt_deg: float = 0.0):
        self.box(f"{key} backing", (x, y + .0022, z), (w + .004, .0035, h + .004), "steel", .0008,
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
        self.box(f"{key} backing", (x + side * .0022, y, z), (.0035, len_y + .004, h_z + .004), "steel", .0008)
        hy, hz = len_y * 0.5, h_z * 0.5
        if side < 0:
            pts = [(x, y - hy, z - hz), (x, y + hy, z - hz), (x, y + hy, z + hz), (x, y - hy, z + hz)]
        else:
            pts = [(x, y + hy, z - hz), (x, y - hy, z - hz), (x, y - hy, z + hz), (x, y + hy, z + hz)]
        return self.badge(key, pts)

    def pane(self, name: str, corners):
        o = self.card(name, corners, [(0, 1, 2, 3)], "glass", facing="any", kind="pane")
        uv = o.data.uv_layers.new().data
        for i, point in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
            uv[i].uv = point
        self.live.append(o)
        return o

    def arch_pane(self, name: str, pts):
        """Curved-top multi-vertex glazing pane nested cleanly inside an arched rollover hoop."""
        n = len(pts)
        o = self.card(name, pts, [tuple(range(n))], "glass", facing="any", kind="pane")
        xs = [p[0] for p in pts]
        zs = [p[2] for p in pts]
        x0, x1 = min(xs), max(xs)
        z0, z1 = min(zs), max(zs)
        dx, dz = max(1e-5, x1 - x0), max(1e-5, z1 - z0)
        uv = o.data.uv_layers.new().data
        for i, p in enumerate(pts):
            uv[i].uv = ((p[0] - x0) / dx, (p[2] - z0) / dz)
        self.live.append(o)
        return o

    def face(self, name: str, xyz, r: float, tile: str | None = None):
        verts = self.circle(r)
        o = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "frame")
        o.location = xyz
        uv = o.data.uv_layers.new().data
        for i, (x, _, z) in enumerate(verts):
            u, v = .5 + .5 * x / r, .5 + .5 * z / r
            uv[i].uv = self.uv(tile, u, v) if tile else (u, v)
        if tile:
            self.atlas_objects.add(o)
        return o

    def needle(self, name: str, xyz, r: float, width: float = .0016):
        outline = [(-width, -.22 * r), (width, -.22 * r), (width, .54 * r), (0, .93 * r), (-width, .54 * r)]
        o = self.card(name, [(x, 0, z) for x, z in outline], [tuple(range(len(outline)))], "ink")
        o.location = xyz
        self.live.append(o)
        return o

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
                   tile: str | None = None, flange_mat: str = "frame"):
        tier2_instrument(self, name, x, y, z, r, action, tile, flange_mat, .95,
                         YAK3_BEZEL_CODE.get(name), flange_frac=2.04)

    def _assign_cubic_uvs(self, o: bpy.types.Object) -> None:
        mesh = o.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "Yak3DialAtlas"), -1)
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

    def _bake_vertex_ao(self, o: bpy.types.Object, atlas_mat_name: str = "Yak3DialAtlas") -> None:
        data = o.data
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
                ao = 1.0 if is_dial else max(0.52, min(1.0, uv2_data[li].uv[0] * 1.08))
                base = li * 4
                rgba[base] = ao
                rgba[base + 1] = ao
                rgba[base + 2] = ao
                rgba[base + 3] = 1.0
        col_attr.data.foreach_set("color", rgba)

    def export(self, output: Path, ext: dict | None = None) -> None:
        self.audit_cards()
        for o in self.covers:
            o.data.materials[0] = self.mat["glass"]
        self.live.append(join_cockpit_meshes("GaugeGlazing", self.covers, self.group))
        for o in list(self.group.objects):
            if o.type != "MESH":
                continue
            bpy.context.view_layer.objects.active = o
            for mod in list(o.modifiers):
                bpy.ops.object.modifier_apply(modifier=mod.name)
            if o not in self.live:
                self._assign_cubic_uvs(o)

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
        for o in self.group.objects:
            if o.type != "MESH":
                continue
            o.data.calc_loop_triangles()
            triangles += len(o.data.loop_triangles)
            surfaces += len(o.data.materials)
        print(f"Yak-3 cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        for o in self.group.objects:
            if o.type != "MESH" or o.location.length > 1e-6:
                o.location.y += COCKPIT_DY
            else:
                o.data.transform(Matrix.Translation((0.0, COCKPIT_DY, 0.0)))
                o.data.update()
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# A-14 Tub, Sealed Sills & Aft Deck, Trusses, Seat, Transparent Rear Glass, Stick & Pedals
# ---------------------------------------------------------------------------


def build_tub_and_truss(c: Yak3ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    canopy_bvh = ext["canopy_bvh"]
    hull_bvh = ext["hull_bvh"]

    # Cabin tub spans y in [-1.706, +0.035] — full length of RearCanopyGlass (y_ext=-1.180 -> y_ckp=-1.705)!
    y_aft = -1.706
    y_fwd = 0.035
    ys = [y_aft + i * (y_fwd - y_aft) / 40 for i in range(41)]

    def tub_half_ring(y: float) -> list[tuple[float, float, float]]:
        sx_sill, sz_sill = canopy_sill_point(y, canopy_bvh, fuse_bvh)
        # Extend upper edge right up to sz_sill to seal cockpit sill strip (CKP-08 / R1-03)
        z_levels = [-0.21, -0.10, 0.02, 0.14, 0.26, min(0.37, sz_sill - 0.022), sz_sill - 0.002]
        inset = 0.015 if (y < -1.62 or y > -0.04) else 0.011
        pts = [(0.0, y, -0.22)]
        for z in z_levels:
            ox = fuselage_outer_x(y, z, fuse_bvh)
            x = max(0.05, min(ox, sx_sill + 0.08) - inset)
            pts.append(_clamp_inside_hull(x, y, z, hull_bvh, margin=inset))
        return pts

    rings = []
    for y in ys:
        sb = tub_half_ring(y)
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        rings.append(port + sb)
    c.skin("Continuous Yak-3 cabin shell", rings, "paint", thickness=0.006, smooth=True)

    # Forward VK-105PF2 engine firewall & aft bulkheads
    fwd_ring = rings[-2]
    c.plate("Forward engine firewall", [(p[0] * 0.95, p[2] - 0.004) for p in fwd_ring], 0.016, .012, "frame", .002)
    aft_ring = rings[1]
    c.plate("Rear canopy closure bulkhead", [(p[0] * 0.93, min(p[2] - 0.006, 0.44)) for p in aft_ring], -1.690, .012, "frame", .002)
    fw_ring = rings[12]
    c.plate("Aft radio bay bulkhead", [(p[0] * 0.96, p[2] - 0.004) for p in fw_ring], -1.160, .014, "frame", .002)

    # Forward anti-glare cowl deck sealing top of instrument panel (y=-0.244) to windscreen foot (y=+0.042)
    # Follows arched panel top smoothly down to sills so ZERO rectangular ledge protrudes above crash arch!
    cowl_ys = [-0.244, -0.190, -0.135, -0.080, -0.025, 0.042]
    cowl_rings = []
    n_cx = 19
    for cy in cowl_ys:
        sx, sz = canopy_sill_point(cy, canopy_bvh, fuse_bvh)
        sx = max(0.10, sx - 0.004)
        t = (cy - (-0.244)) / (0.042 - (-0.244))
        zc = 0.526 * (1.0 - t) + 0.536 * t
        z_edge = sz - 0.012 * (1.0 - t)
        row = []
        for j in range(n_cx):
            u = -1.0 + 2.0 * j / (n_cx - 1)
            x = u * sx
            z_prof = z_edge + (zc - z_edge) * (max(0.0, 1.0 - u * u) ** 0.85)
            row.append(_clamp_inside_hull(x, cy, z_prof, hull_bvh, margin=0.008))
        cowl_rings.append(row)
    c.skin("Forward cowl glare deck", cowl_rings, "paint", thickness=0.005, smooth=True)

    # CKP-11 / R2-01: Continuous sealed A-14 aft turtledeck shelf running ALL THE WAY back to RearCanopyGlass
    # rear tip (-1.706!), with raised outer coaming rim (+22 mm inside RearCanopyGlass) sealing 100% of hull!
    aft_deck_rings = []
    deck_center_z: dict[float, float] = {}
    for ay in (-1.706, -1.655, -1.585, -1.500, -1.425, -1.320, -1.180, -1.035):
        sx, sz = canopy_sill_point(ay, canopy_bvh, fuse_bvh)
        sx = max(0.08, sx - 0.002)
        row = []
        for u in (-1.0, -0.82, -0.52, -0.25, 0.0, 0.25, 0.52, 0.82, 1.0):
            x = u * sx
            sgn = 1.0 if x >= 0 else -1.0
            hx, _, _, _ = canopy_bvh.ray_cast(Vector((sgn * 1.2, ay, sz + 0.022)), Vector((-sgn, 0.0, 0.0)), 1.3)
            if hx is not None and abs(x) > abs(hx.x) - 0.003:
                x = sgn * max(0.0, abs(hx.x) - 0.003)
            ht_f, _, _, _ = fuse_bvh.ray_cast(Vector((x, ay, 1.2)), Vector((0.0, 0.0, -1.0)), 1.6)
            ht_c, _, _, _ = canopy_bvh.ray_cast(Vector((x, ay, 1.4)), Vector((0.0, 0.0, -1.0)), 1.8)
            edge_lip = 0.022 if abs(u) > 0.90 else 0.012
            z = sz + edge_lip + 0.010 * (max(0.0, 1.0 - u * u) ** 0.70)
            if ht_f is not None and ht_f.z > 0.35:
                z = max(z, ht_f.z + 0.006)
            if ht_c is not None and ht_c.z > 0.35:
                z = min(z, ht_c.z - 0.004)
            row.append((x, ay, z))
            if u == 0.0:
                deck_center_z[ay] = z
        aft_deck_rings.append(row)
    c.skin("Aft RSI-4M radio deck cover", aft_deck_rings, "paint", thickness=0.005, smooth=True)
    # R2-04: Detailed aft RSI-4M deck radio unit (beveled lid, cooling ribs, corner latches) & porcelain antenna insulator
    z_rad = deck_center_z[-1.320]
    c.box("Aft RSI-4M deck housing", (-0.055, -1.320, z_rad + 0.018), (0.128, 0.144, 0.044), "frame", 0.004)
    c.box("Aft RSI-4M lid plate", (-0.055, -1.320, z_rad + 0.042), (0.118, 0.132, 0.008), "paint", 0.002)
    for rx_off in (-0.034, 0.0, 0.034):
        c.box("Aft RSI-4M cooling rib", (-0.055 + rx_off, -1.320, z_rad + 0.047), (0.008, 0.112, 0.004), "frame", 0.001)
    for dx_l, dy_l in ((-0.052, -0.058), (0.052, -0.058), (-0.052, 0.058), (0.052, 0.058)):
        c.disk("Aft RSI-4M lid fastener", (-0.055 + dx_l, -1.320 + dy_l, z_rad + 0.046), 0.0042, 0.004, "brass", 8, (0, 0, 1))
    z_ant = deck_center_z[-1.425]
    c.disk("Rear aerial base grommet", (0.0, -1.425, z_ant + 0.005), 0.013, 0.010, "black", 16, (0, 0, 1))
    c.disk("Rear aerial ceramic collar", (0.0, -1.425, z_ant + 0.014), 0.0095, 0.008, "alloy", 16, (0, 0, 1))
    c.disk("Rear aerial ceramic dome", (0.0, -1.425, z_ant + 0.022), 0.0068, 0.008, "alloy", 14, (0, 0, 1))
    c.disk("Rear aerial terminal nut", (0.0, -1.425, z_ant + 0.028), 0.0042, 0.005, "brass", 6, (0, 0, 1))
    c.rod("Internal aerial lead wire", (0.0, -1.425, z_ant + 0.028), (0.0, -1.445, 0.690), 0.0020, "steel", 8)

    # CKP-07: Structural A-14 floor pan + low control tunnel + TWIN DIAMOND-TREAD FOOT TROUGHS!
    # Raised slightly above exterior FallbackFloor (z_max=-0.105) so diamond-tread troughs run heel-to-toe!
    floor_rings = []
    for y in ys[8:-1]:
        w = min(0.35, max(0.24, fuselage_outer_x(y, -0.145, fuse_bvh) - 0.022))
        floor_rings.append([(-w, y, -0.144), (0.0, y, -0.148), (w, y, -0.144)])
    c.skin("Cockpit floor pan", floor_rings, "paint", thickness=0.008, smooth=False)
    c.box("Control torque tunnel", (0.0, -0.58, -0.102), (0.092, 0.92, 0.068), "frame", 0.006)
    for side in (-1, 1):
        # Twin metallic sheet-metal foot troughs with continuous diamond-tread non-slip heel plates
        fx = side * 0.148
        c.box(f"Foot trough tray {'R' if side > 0 else 'L'}", (fx, -0.44, -0.114), (0.148, 0.66, 0.026), "paint", 0.002)
        c.box(f"Foot trough inner rail {'R' if side > 0 else 'L'}", (fx - side * 0.072, -0.44, -0.098), (0.008, 0.66, 0.030), "frame", 0.0015)
        c.box(f"Foot trough outer rail {'R' if side > 0 else 'L'}", (fx + side * 0.072, -0.44, -0.098), (0.008, 0.66, 0.030), "frame", 0.0015)
        c.box(f"Diamond tread heel plate {'R' if side > 0 else 'L'}", (fx, -0.43, -0.099), (0.132, 0.62, 0.007), "tread", 0.001)

    # Welded 30KhGSA Chrome-Moly Tubular Steel Side Trusses (tucked neatly against wall, NO Western tabletops!)
    truss_ys = (-1.14, -0.86, -0.58, -0.30, -0.02)
    for side in (-1, 1):
        sname = "Port" if side < 0 else "Starboard"
        upper_nodes, mid_nodes, lower_nodes = [], [], []
        for ty in truss_ys:
            sx_sill, sz_sill = canopy_sill_point(ty, canopy_bvh, fuse_bvh)
            ox_top = min(fuselage_outer_x(ty, sz_sill - 0.024, fuse_bvh), sx_sill + 0.03)
            ox_mid = fuselage_outer_x(ty, 0.18, fuse_bvh)
            ox_bot = fuselage_outer_x(ty, -0.10, fuse_bvh)
            upper_nodes.append(_clamp_inside_hull(side * max(0.24, ox_top - 0.024), ty, sz_sill - 0.026, hull_bvh, margin=0.018))
            mid_nodes.append(_clamp_inside_hull(side * max(0.24, ox_mid - 0.024), ty, 0.180, hull_bvh, margin=0.018))
            lower_nodes.append(_clamp_inside_hull(side * max(0.22, ox_bot - 0.026), ty, -0.105, hull_bvh, margin=0.018))

        c.tube(f"{sname} upper chrome-moly longeron", upper_nodes, 0.0105, "frame", 3)
        c.tube(f"{sname} mid chrome-moly stringer", mid_nodes, 0.0085, "frame", 3)
        c.tube(f"{sname} lower chrome-moly longeron", lower_nodes, 0.0105, "frame", 3)

        for idx in range(len(truss_ys)):
            c.rod(f"{sname} truss vertical post", lower_nodes[idx], mid_nodes[idx], 0.0095, "frame", 12)
            l_pt = Vector(lower_nodes[idx])
            m_pt = Vector(mid_nodes[idx])
            c.box(f"{sname} lower truss gusset", (l_pt.x + side * 0.002, l_pt.y, l_pt.z), (0.020, 0.030, 0.024), "frame", 0.003)
            c.box(f"{sname} mid truss gusset", (m_pt.x + side * 0.002, m_pt.y, m_pt.z), (0.020, 0.030, 0.022), "frame", 0.003)
            if idx + 1 < len(truss_ys):
                if idx % 2 == 0:
                    c.rod(f"{sname} truss diagonal", lower_nodes[idx], mid_nodes[idx + 1], 0.0082, "frame", 10)
                else:
                    c.rod(f"{sname} truss diagonal", mid_nodes[idx], lower_nodes[idx + 1], 0.0082, "frame", 10)

        # CKP-08 / R2-01: Authentic Yak-3 24 mm raised A-14 lower canopy sill coaming rail hugging canopy_bvh
        # along BOTH full sills (y=-1.66..+0.025), eliminating 100% of grazing exterior FuselageCenter magenta slivers!
        sill_in, sill_mid, sill_bot, sill_top = [], [], [], []
        for y in ys[1:]:
            sx, sz = canopy_sill_point(y, canopy_bvh, fuse_bvh)
            p_in = _clamp_inside_hull(side * (sx - 0.044), y, sz - 0.014, hull_bvh, margin=0.008)
            hx_b, _, _, _ = canopy_bvh.ray_cast(Vector((side * 1.2, y, sz + 0.006)), Vector((-side, 0.0, 0.0)), 1.3)
            hx_t, _, _, _ = canopy_bvh.ray_cast(Vector((side * 1.2, y, sz + 0.026)), Vector((-side, 0.0, 0.0)), 1.3)
            x_bot = (abs(hx_b.x) - 0.003) if (hx_b is not None and abs(hx_b.x) > 0.08) else (sx - 0.003)
            x_top = (abs(hx_t.x) - 0.003) if (hx_t is not None and abs(hx_t.x) > 0.08) else (x_bot - 0.004)
            z_top = sz + (0.026 if y > -1.45 else 0.018)
            ht_c, _, _, _ = canopy_bvh.ray_cast(Vector((side * x_top, y, 1.3)), Vector((0.0, 0.0, -1.0)), 1.6)
            if ht_c is not None and ht_c.z > 0.35:
                z_top = min(z_top, ht_c.z - 0.004)
            sill_in.append(p_in)
            sill_mid.append((side * (0.5 * (abs(p_in[0]) + x_bot)), y, sz + 0.004))
            sill_bot.append((side * x_bot, y, sz + 0.005))
            sill_top.append((side * x_top, y, z_top))
        sill_rings = [sill_in, sill_mid, sill_bot, sill_top] if side > 0 else [sill_top, sill_bot, sill_mid, sill_in]
        c.skin("Cockpit sill ledge", sill_rings, "frame", thickness=0.006, smooth=False)

    # Seat, pleated dark leather backrest, draped harness & transparent rear armored glass
    build_rear_seat_and_armour_glass(c, ext)

    # CKP-07 / R1-08: Cross-Bar-Linked Ribbed Cast-Aluminum Rudder Pedals w/ Riveted Brown Leather Buckled Straps!
    c.rod("Rudder cross-bar shaft", (-0.285, -0.140, -0.058), (0.285, -0.140, -0.058), 0.012, "frame", 14)
    for sx in (-0.215, 0.215):
        c.box("Rudder cross-bar bracket", (sx, -0.140, -0.104), (0.024, 0.036, 0.114), "frame", 0.003)
    for side in (-1, 1):
        px = side * 0.148
        pname = "RudderPedalLeft" if side < 0 else "RudderPedalRight"
        # Flat stitched saddle-brown leather toe strap loop wrapping cleanly over pedal front (sim_il2_yak3)
        strap_pts = [
            (px - 0.048, -0.106, 0.036), (px - 0.048, -0.148, 0.044),
            (px - 0.024, -0.160, 0.048), (px + 0.024, -0.160, 0.048),
            (px + 0.048, -0.148, 0.044), (px + 0.048, -0.106, 0.036),
        ]
        s_rings = []
        for sp in strap_pts:
            s_rings.append([
                (sp[0], sp[1] - 0.0028, sp[2] - 0.012), (sp[0], sp[1] + 0.0028, sp[2] - 0.012),
                (sp[0], sp[1] + 0.0028, sp[2] + 0.012), (sp[0], sp[1] - 0.0028, sp[2] + 0.012),
                (sp[0], sp[1] - 0.0028, sp[2] - 0.012),
            ])
        pedal_parts = [
            c.disk("Rudder pedal pivot collar", (px, -0.140, -0.058), 0.018, 0.036, "frame", 14, (1, 0, 0)),
            c.rod("Rudder pedal torque arm", (px, -0.140, -0.058), (px, -0.105, 0.048), 0.010, "steel", 12),
            c.rod("Rudder pedal side arm", (px + side * 0.018, -0.140, -0.058), (px + side * 0.018, -0.106, 0.036), 0.0085, "steel", 12),
            c.plate("VVS cast rudder pedal", [
                (px - 0.048, -0.024), (px + 0.048, -0.024), (px + 0.052, 0.018),
                (px + 0.040, 0.112), (px - 0.040, 0.112), (px - 0.052, 0.018),
            ], -0.108, 0.015, "alloy", 0.004),
            c.skin("Rudder pedal toe strap", s_rings, "leather", thickness=0.0, smooth=False),
            # Riveted side mounts & rectangular brass/steel buckle frame on front of leather strap
            c.box("Pedal strap buckle", (px + side * 0.016, -0.163, 0.048), (0.018, 0.006, 0.028), "brass", 0.0015),
            c.box("Pedal buckle cutout", (px + side * 0.016, -0.165, 0.048), (0.010, 0.004, 0.020), "leather", 0.001),
            c.rod("Pedal buckle pin", (px + side * 0.016, -0.166, 0.036), (px + side * 0.016, -0.166, 0.060), 0.0014, "alloy", 8),
        ]
        for bx in (-0.028, -0.016, -0.004):
            pedal_parts.append(c.disk("Strap eyelet hole", (px + side * bx, -0.1635, 0.048), 0.0022, 0.002, "black", 8, (0, 1, 0)))
        for rz in (-0.004, 0.024, 0.052, 0.080):
            pedal_parts.append(c.box("Pedal tread rib", (px, -0.112, rz), (0.074, 0.005, 0.007), "steel", 0.001))
        c.animated_specs.append((pname, pedal_parts, (px, -0.140, -0.058), None))

    # CKP-07 / R1-08: Authentic Lengthened Curved Single-Grip Yak-3 Control Column (`ControlColumn`)
    boot_rings = []
    n_rad = 22
    for i in range(13):
        t = i / 12.0
        z = -0.105 + t * 0.086
        cy_r = -0.520 - t * 0.014
        base_r = 0.048 * (1.0 - t) + 0.018 * t
        pleat = 0.0055 * math.sin(t * math.pi * 6.0) * math.sin(t * math.pi)
        rr = max(0.016, base_r + pleat)
        boot_rings.append([
            (rr * math.cos(math.tau * j / n_rad), cy_r + rr * math.sin(math.tau * j / n_rad), z)
            for j in range(n_rad)
        ])
    c.skin("Control column bellows boot", [r + [r[0]] for r in boot_rings], "rubber", thickness=0.003, smooth=True)

    # Tall curved Yak-3 single-grip stick w/ textured dark grip, machined silver trigger head & hinged brake lever!
    col_parts = [
        c.tube("Yak-3 curved control column", [
            (0.0, -0.520, -0.095), (0.0, -0.542, 0.005), (-0.002, -0.576, 0.112), (-0.004, -0.606, 0.214),
        ], 0.0145, "frame", 4),
        c.rod("Yak-3 stick grip body", (-0.004, -0.606, 0.212), (-0.004, -0.628, 0.336), 0.0176, "rubber", 22),
        c.disk("Yak-3 grip bottom collar", (-0.004, -0.607, 0.214), 0.020, 0.012, "steel", 18, (0, -0.18, 0.98)),
        c.disk("Yak-3 stick trigger cap", (-0.004, -0.630, 0.340), 0.0185, 0.018, "steel", 20, (0, -0.18, 0.98)),
        c.box("Yak-3 trigger guard hood", (-0.004, -0.623, 0.347), (0.015, 0.018, 0.007), "black", 0.002),
        # Realistic compact top ShVAK cannon & UBS MG dual fire buttons
        c.knob_sculpted("ShVAK 20mm fire button", -0.009, -0.642, 0.348, 0.0055, 0.005, 0.0055, "red"),
        c.knob_sculpted("UBS 12.7mm fire button", 0.006, -0.642, 0.346, 0.0048, 0.0045, 0.0048, "black"),
        # Prominent hinged brushed-alloy pneumatic wheel-brake lever along front grip face (`sim_il2_yak3_right_console_seat`)
        c.box("Brake lever hinge lug", (-0.004, -0.606, 0.326), (0.012, 0.016, 0.014), "alloy", 0.002),
        c.tube("Pneumatic wheel brake lever", [
            (-0.004, -0.602, 0.326), (-0.004, -0.576, 0.304), (-0.004, -0.570, 0.258), (-0.004, -0.584, 0.220),
        ], 0.0046, "alloy", 3),
        c.tube("Pneumatic brake hose", [
            (-0.012, -0.600, 0.212), (-0.018, -0.562, 0.102), (-0.016, -0.536, 0.004), (-0.011, -0.520, -0.088),
        ], 0.0032, "rubber", 3),
    ]
    c.animated_specs.append(("ControlColumn", col_parts, (0.0, -0.520, -0.095), None))


# ---------------------------------------------------------------------------
# Bubble Canopy Glazing, Curved A-14 Lightening-Hole Arch, Flush 64 mm Armour & Overhead
# ---------------------------------------------------------------------------


def build_canopy_and_armour(c: Yak3ShowcaseCockpit, ext: dict) -> dict:
    canopy_bvh = ext["canopy_bvh"]
    wind_bvh = ext["windscreen_bvh"]
    hood_bvh = ext["hood_bvh"]
    fuse_bvh = ext["fuselage_bvh"]
    hull_bvh = ext["hull_bvh"]

    y_tail = -1.580
    y_rear_hoop = -1.005
    y_bow = -0.360
    y_foot = 0.012

    def ring_at(y: float, bvh: BVHTree, count: int = 45, inset: float = 0.004):
        sx, sz = canopy_sill_point(y, canopy_bvh, fuse_bvh)
        return sample_canopy_ring(y, bvh, sz, sx, count=count, inset=inset)

    def seat_bow_feet(pts: list[tuple[float, float, float]], drop: float = 0.024) -> list[tuple[float, float, float]]:
        """R2-01: Extend both lower canopy-bow feet cleanly down into the sill rail so zero floating gap shows."""
        p0, p1 = pts[0], pts[-1]
        f0 = _clamp_inside_hull(p0[0], p0[1], p0[2] - drop, hull_bvh, margin=0.009)
        f1 = _clamp_inside_hull(p1[0], p1[1], p1[2] - drop, hull_bvh, margin=0.009)
        return [f0, *pts, f1]

    foot_bow = seat_bow_feet(_smooth_curve(ring_at(y_foot, wind_bvh, count=41), passes=2), drop=0.014)
    wind_bow = seat_bow_feet(_smooth_curve(ring_at(y_bow, canopy_bvh, count=97), passes=6), drop=0.016)
    rear_bow = seat_bow_feet(_smooth_curve(ring_at(y_rear_hoop, hood_bvh, count=65), passes=4), drop=0.018)
    tail_bow = seat_bow_feet(_smooth_curve(ring_at(y_tail, hood_bvh, count=33), passes=2), drop=0.012)

    # 1. Outer blown Plexiglas glazing (`HoodPane` sliding + rear, `QuarterPanes` windscreen)
    hood_ys = [y_tail + i * (y_bow - y_tail) / 18.0 for i in range(19)]
    hood_rings = [ring_at(yy, hood_bvh, count=45) for yy in hood_ys[:-1]] + [ring_at(y_bow, canopy_bvh, count=45)]
    c.live.append(c.skin("HoodPane", hood_rings, "glass", smooth=True))

    y_glass = y_bow + 0.005
    ws_ys = [y_glass + i * (y_foot - y_glass) / 9.0 for i in range(10)]
    ws_rings = [ring_at(y_bow, canopy_bvh, count=45)] + [ring_at(yy, wind_bvh, count=45) for yy in ws_ys]
    c.live.append(c.skin("QuarterPanes", ws_rings, "glass", smooth=True))

    # 2. CKP-02 / R1-02: Sleek Flush Internal 64 mm Laminated Armoured Windscreen (`ArmourPane` @ 51.0 deg)
    # ZERO dark floating rectangular box cage, ZERO vertical legs, ZERO diagonal corner struts, ZERO wide header shelf!
    c_bl = Vector((-0.128, -0.075, 0.560))
    c_br = Vector((+0.128, -0.075, 0.560))
    c_tr = Vector((+0.086, -0.260, 0.710))
    c_tl = Vector((-0.086, -0.260, 0.710))
    inner_ws = [c_bl, c_br, c_tr, c_tl]

    pane_n = (c_br - c_bl).cross(c_tl - c_bl).normalized()
    if pane_n.y < 0:
        pane_n = -pane_n

    c.pane("ArmourPane", [tuple(p) for p in inner_ws])

    slab_d = 0.022
    for p in inner_ws:
        ht, _, _, _ = wind_bvh.ray_cast(p, pane_n, 0.25)
        if ht is not None:
            slab_d = min(slab_d, max(0.015, (ht - p).length - 0.012))

    pane_ctr = sum(inner_ws, Vector((0.0, 0.0, 0.0))) * 0.25
    inner_edge_ws = [p + (pane_ctr - p).normalized() * 0.0025 for p in inner_ws]
    outer_edge_ws = [p + pane_n * slab_d for p in inner_edge_ws]
    c.live.append(c.mesh(
        "ArmourEdge",
        [tuple(p) for p in outer_edge_ws] + [tuple(p) for p in inner_edge_ws],
        [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)],
        "armour_edge", smooth=False,
    ))
    # Subtle flush bottom rubber seating gasket along the forward glare deck directly beneath ArmourPane
    c.box("Armour sill seal", (0.0, -0.072, 0.556), (0.252, 0.018, 0.010), "rubber", 0.002)

    # 3. Clean Smooth Curved A-14 Canopy Bows + Riveted Lightening-Hole Inner Flanges on Windscreen Arch (R1-09)
    bow_prof = [
        (-0.0095, 0.000), (0.0095, 0.000),
        (0.0108, 0.0035), (0.0098, 0.012),
        (0.0062, 0.016), (-0.0062, 0.016),
        (-0.0098, 0.012), (-0.0108, 0.0035),
    ]
    light_bow_prof = [(u * 0.78, v * 0.80) for u, v in bow_prof]
    seal_prof = [(-0.0022, 0.000), (0.0022, 0.000), (0.0022, 0.0034), (-0.0022, 0.0034)]

    shadows = []
    for name, bow, prof, bow_y, screws in (
        ("Inner Foot", foot_bow, light_bow_prof, y_foot, (11, 21, 31)),
        ("Inner Windscreen", wind_bow, bow_prof, y_bow, (14, 30, 49, 68, 84)),
        ("Inner HoodRear", rear_bow, light_bow_prof, y_rear_hoop, (12, 33, 54)),
        ("Inner HoodTail", tail_bow, light_bow_prof, y_tail, ()),
    ):
        ctr = Vector((0.0, bow_y, 0.42))
        c.swept_section(
            name, bow, prof, lambda p, cc=ctr: (cc - p).normalized(),
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5),
        )
        shadows.append(c.tube(f"{name} shadow", bow, 0.0055, "frame", 3))
        if name in {"Inner Windscreen", "Inner HoodRear"}:
            seal_pts = [Vector(p) + (ctr - Vector(p)).normalized() * 0.0035 for p in bow[1:-1]]
            c.swept_section(f"{name} seal", seal_pts, seal_prof, lambda p, cc=ctr: (cc - p).normalized(), "rubber", split_deg=35.0)
        for idx in screws:
            p = Vector(bow[idx])
            in_n = (ctr - p).normalized()
            c.screw(tuple(p + in_n * 0.015), 0.0024, tuple(in_n))
        lift = 0.016 if prof is bow_prof else 0.016 * 0.80
        rivet_polyline(c, f"{name} rivet", bow, lambda p, cc=ctr: (cc - p).normalized(), lift, every=5, radius=0.0014, skip_ends=5)

    # R1-09: Authentic Yak-3 flush recessed lightening holes punched evenly all along Inner Windscreen A-14 arch!
    ws_ctr = Vector((0.0, y_bow, 0.42))
    for idx in (8, 15, 22, 29, 36, 42, 56, 62, 69, 76, 83, 90):
        p = Vector(wind_bow[idx])
        in_n = (ws_ctr - p).normalized()
        hole_pos = p + in_n * 0.0108 - Vector((0.0, 0.0085, 0.0))
        c.disk("Windscreen lightening hole", tuple(hole_pos), 0.0044, 0.0025, "black", 12, (0, 1, 0))

    # 4. CKP-09 / R1-02: Compact Overhead Crown Rear-View Mirror & Upper-Right Red Canopy Jettison Ball on Arch!
    crown_pt = Vector(wind_bow[len(wind_bow) // 2])
    mir_z = crown_pt.z - 0.024
    c.rod("Overhead mirror stalk", (0.0, y_bow, crown_pt.z - 0.004), (0.0, y_bow - 0.004, mir_z + 0.008), 0.0032, "frame", 10)
    c.box("Overhead mirror housing", (0.0, y_bow - 0.006, mir_z), (0.064, 0.009, 0.024), "frame", 0.0025, (math.radians(8), 0, 0))
    c.box("Overhead mirror glass", (0.0, y_bow - 0.010, mir_z), (0.056, 0.003, 0.018), "mirror", 0.0008, (math.radians(8), 0, 0))

    # Signature RED canopy-jettison pull ball on short braided cord hugging upper-right windscreen arch crown!
    jet_eye1 = Vector(wind_bow[45])  # just starboard of center crown (49)
    jet_mid = Vector(wind_bow[41])   # follows arch curvature smoothly (no V-dip!)
    jet_eye2 = Vector(wind_bow[37])  # upper-right shoulder of crown arch
    in1 = (ws_ctr - jet_eye1).normalized()
    inm = (ws_ctr - jet_mid).normalized()
    in2 = (ws_ctr - jet_eye2).normalized()
    p_e1 = jet_eye1 + in1 * 0.015
    p_mid = jet_mid + inm * 0.022
    p_e2 = jet_eye2 + in2 * 0.015
    p_ball = Vector((p_e2.x - 0.004, y_bow - 0.008, p_e2.z - 0.018))
    c.disk("Jettison lanyard eyelet", tuple(p_e1), 0.0042, 0.005, "steel", 10, tuple(in1))
    c.disk("Jettison clip eyelet", tuple(p_e2), 0.0042, 0.005, "steel", 10, tuple(in2))
    c.tube("Canopy jettison lanyard", [
        tuple(p_e1), tuple(p_mid), tuple(p_e2), tuple(p_ball),
    ], 0.0018, "rubber", 3)
    c.knob_sculpted("Canopy jettison red ball", p_ball.x, p_ball.y, p_ball.z, 0.0115, 0.0115, 0.0115, "red")

    # 5. Clean Smooth Sill Rails w/ Tangent-Continuous Forward Sill Corner (R1-09: zero angular bevel kink!)
    sill_prof = [
        (-0.0095, 0.000), (0.0095, 0.000),
        (0.0105, 0.004), (0.0095, 0.014),
        (0.0055, 0.017), (-0.0055, 0.017),
        (-0.0095, 0.014), (-0.0105, 0.004),
    ]
    hood_sill_ys = [y_tail + i * (y_bow - y_tail) / 16.0 for i in range(17)]
    ws_sill_ys = [y_bow + i * (y_foot - y_bow) / 8.0 for i in range(1, 9)]
    full_ys = hood_sill_ys + ws_sill_ys
    split_i = len(hood_sill_ys) - 1  # exact y_bow index!
    for side in (-1, 1):
        full_pts = []
        inw = Vector((-side * 0.85, 0.0, -0.35)).normalized()
        for sy in full_ys:
            sx, sz = canopy_sill_point(sy, canopy_bvh, fuse_bvh)
            base = snap_to_bvh((side * sx, sy, sz + 0.004), canopy_bvh)
            pt = base + inw * 0.004
            full_pts.append((pt.x, sy, pt.z))
        full_pts[0] = tail_bow[0] if tail_bow[0][0] * side > 0 else tail_bow[-1]
        # Smooth ONLY across the forward windscreen/hood corner junction (split_i-2 .. split_i+2) so aft rail hugs HoodPane <= 20 mm!
        for _ in range(3):
            for k in range(split_i - 2, split_i + 3):
                a, b, d = Vector(full_pts[k - 1]), Vector(full_pts[k]), Vector(full_pts[k + 1])
                m = b * 0.50 + (a + d) * 0.25
                full_pts[k] = (m.x, full_pts[k][1], m.z)
        sfx = "R" if side > 0 else "L"
        for seg_name, seg_pts in (
            ("HoodSill", full_pts[:split_i + 1]),
            ("WindscreenSill", full_pts[split_i:]),
        ):
            c.swept_section(
                f"Inner {seg_name}{sfx}", seg_pts, sill_prof,
                lambda _p, s=side: Vector((-s * 0.85, 0.0, -0.45)).normalized(),
                "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5, 6),
            )
            sh_pts = [_clamp_inside_hull(p[0] - side * 0.018, p[1], p[2] - 0.012, hull_bvh, margin=0.022) for p in seg_pts]
            shadows.append(c.tube(f"{seg_name}{sfx} shadow", sh_pts, 0.005, "frame", 2))

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))
    rake_deg = math.degrees(math.atan2(pane_n.z, pane_n.y))
    return {"armour_rake_deg": round(rake_deg, 2), "armour_normal": [round(v, 4) for v in pane_n]}


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: Yak3ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    canopy_bvh = ext["canopy_bvh"]
    rings = []
    for y in (-1.54, -1.16, -0.80, -0.44, -0.18, 0.02):
        sx, sz = canopy_sill_point(y, canopy_bvh, fuse_bvh)
        ox = min(fuselage_outer_x(y, sz, fuse_bvh), sx + 0.04) - 0.015
        ox_mid = fuselage_outer_x(y, 0.12, fuse_bvh) - 0.015
        rings.append([
            (ox, y, sz), (ox_mid, y, 0.12), (ox_mid * 0.65, y, -0.18),
            (-ox_mid * 0.65, y, -0.18), (-ox_mid, y, 0.12), (-ox, y, sz),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [
        (-0.244, 0.248), (0.244, 0.248), (0.244, 0.484), (0.172, 0.526), (-0.172, 0.526), (-0.244, 0.484),
    ], -0.238, 0.010, "frame", 0))
    # Shadow proxy covers ONLY lower shoulder-height solid steel armour (z <= 0.44), leaving RearArmourPane sunlit!
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-0.21, 0.04), (0.21, 0.04), (0.19, 0.44), (-0.19, 0.44),
    ], -1.048, 0.012, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="yak3_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "yak3_cockpit_atlas.png")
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
            for key in ("crinkle", "metal", "frame", "steel", "rubber", "tread")
        }

        c = Yak3ShowcaseCockpit(atlas_path, surface_maps)
        build_tub_and_truss(c, ext)
        armour_info = build_canopy_and_armour(c, ext)
        build_panel_and_sight(c, ext, cockpit_eye().z, _clamp_inside_hull)
        build_consoles(c, ext, fuselage_outer_x, _clamp_inside_hull)
        build_shadow_proxy(c, ext)
        c.export(output, ext)
        print(f"[yak3-cockpit] armour={armour_info}")


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_yak3_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path, default=Path("game/assets/aircraft/yak3/model/yak3_lod0.glb"))
    parser.add_argument("--output", type=Path, default=Path("game/assets/aircraft/yak3/model/yak3_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
