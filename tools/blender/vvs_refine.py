"""Shared refine stage for the six VVS aircraft (spec 0119).

The donor meshes of four of these aircraft are no longer on disk, but the adapted scene is.
``art/aircraft/<id>/<id>_base.blend`` is that scene, frozen: it is an *input* and is never saved
again. ``refine_<id>.py`` opens it, corrects the shape against the references of spec 0119 and calls
``finish()``, which re-packs the UV atlas, re-bakes, repaints, and writes ``<id>.blend`` and
``<id>_lod0.glb``. Running it twice gives the same result.

    blender -b --python tools/blender/refine_<id>.py -- --fast --shots "side:270,0,14"
    blender -b --python tools/blender/refine_<id>.py

``--fast`` skips UVs, bakes and paint, writes a scratch GLB and touches nothing in the repository.
``--shots`` renders clay previews with the airframe's back faces culled, as the game does, so
inside-out skin shows as a hole. Shot: ``name:yaw,pitch,distance[,x,y,z]`` with the gallery's yaw
(0 astern, 90 starboard, 180 nose-on, 270 port) and a target in the Blender frame.

Frame: Blender, +X starboard, +Y nose, +Z up, metres.
"""

from __future__ import annotations

import argparse
import math
import os
import shutil
import subprocess
import sys
from contextlib import contextmanager
from typing import Callable, Iterator, Sequence

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wave3_builder_lib import (  # noqa: E402
    bake_buffers_and_ao,
    export_aircraft_glb,
    join_objects,
    make_material,
    pack_shared_uv_atlas,
    set_smooth_shading,
    set_tag_attribute,
)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SCRATCH = os.path.expanduser("~/.cache/iron-skies/vvs")


def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--fast", action="store_true", help="geometry only; scratch output")
    ap.add_argument("--shots", default="", help="name:yaw,pitch,dist[,x,y,z];...")
    return ap.parse_args(argv)


def open_base(aircraft: str) -> None:
    path = os.path.join(ROOT, "art/aircraft", aircraft, f"{aircraft}_base.blend")
    bpy.ops.wm.open_mainfile(filepath=path)
    bpy.context.view_layer.update()


def obj(name: str) -> bpy.types.Object:
    return bpy.data.objects[name]


@contextmanager
def world_bmesh(o: bpy.types.Object) -> Iterator[bmesh.types.BMesh]:
    """Edit a mesh in world coordinates; written back on exit."""
    bm = bmesh.new()
    bm.from_mesh(o.data)
    mw = o.matrix_world.copy()
    bm.transform(mw)
    bm.normal_update()
    yield bm
    bm.transform(mw.inverted())
    bm.normal_update()
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()


def new_object(name: str, bm: bmesh.types.BMesh, mat: bpy.types.Material | str,
               parent: bpy.types.Object | None = None, tag: int | None = None,
               smooth_deg: float | None = 35.0, collection: str = "Exterior") -> bpy.types.Object:
    """World-space bmesh -> object (freed here). Adds UVs, material, optional paint tag."""
    me = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    col = bpy.data.collections.get(collection) or bpy.context.scene.collection
    col.objects.link(o)
    me.materials.append(bpy.data.materials[mat] if isinstance(mat, str) else mat)
    box_uvs(o)
    if tag is not None:
        set_tag_attribute(o, tag)
    if smooth_deg is not None and me.polygons:
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        me.set_sharp_from_angle(angle=math.radians(smooth_deg))
    if parent is not None:
        bpy.context.view_layer.update()
        o.parent = parent
        o.matrix_parent_inverse = parent.matrix_world.inverted()
    bpy.context.view_layer.update()
    return o


def box_uvs(o: bpy.types.Object, scale: float = 0.5) -> None:
    me = o.data
    uv = me.uv_layers.get("UVMap") or me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        n = [abs(c) for c in poly.normal]
        a, b = ((0, 1) if n[2] >= max(n[0], n[1]) else (1, 2) if n[0] >= n[1] else (0, 2))
        for li in poly.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            uv.data[li].uv = (co[a] * scale + 0.5, co[b] * scale + 0.5)


# --- primitives (append to a world-space bmesh) -------------------------------------------------

def _frame(direction: Vector) -> tuple[Vector, Vector]:
    d = direction.normalized()
    ref = Vector((0, 0, 1)) if abs(d.z) < 0.9 else Vector((1, 0, 0))
    u = ref.cross(d).normalized()
    return u, d.cross(u).normalized()


def add_loft(bm: bmesh.types.BMesh, rings: Sequence[Sequence], closed: bool = True,
             cap_start: bool = True, cap_end: bool = True) -> list[bmesh.types.BMFace]:
    """Skin equal-length rings. A closed, capped loft is oriented outward."""
    vs = [[bm.verts.new(p) for p in ring] for ring in rings]
    n = len(vs[0])
    faces = []
    for a, b in zip(vs, vs[1:]):
        for j in range(n if closed else n - 1):
            k = (j + 1) % n
            faces.append(bm.faces.new((a[j], a[k], b[k], b[j])))
    if closed and cap_start:
        faces.append(bm.faces.new(list(reversed(vs[0]))))
    if closed and cap_end:
        faces.append(bm.faces.new(vs[-1]))
    if closed:
        bmesh.ops.recalc_face_normals(bm, faces=faces)
    return faces


def add_tube(bm: bmesh.types.BMesh, points: Sequence, radius: float | Sequence[float],
             segs: int = 10, cap: bool = True) -> None:
    """Round bar through points (parallel-transported frame, so bends do not twist)."""
    pts = [Vector(p) for p in points]
    rad = [radius] * len(pts) if isinstance(radius, (int, float)) else list(radius)
    u, _ = _frame(pts[1] - pts[0])
    rings = []
    for i, p in enumerate(pts):
        d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        u = (u - d * u.dot(d)).normalized()
        v = d.cross(u)
        rings.append([p + (u * math.cos(t) + v * math.sin(t)) * rad[i]
                      for t in (math.tau * k / segs for k in range(segs))])
    add_loft(bm, rings, cap_start=cap, cap_end=cap)


def add_box(bm: bmesh.types.BMesh, center, size, rot: Matrix | None = None) -> None:
    m = Matrix.Translation(Vector(center)) @ (rot.to_4x4() if rot else Matrix.Identity(4))
    bmesh.ops.create_cube(bm, size=1.0, matrix=m @ Matrix.Diagonal((*size, 1.0)))


def add_ball(bm: bmesh.types.BMesh, center, radii, segs: int = 14, rings: int = 9,
             rot: Matrix | None = None) -> None:
    m = Matrix.Translation(Vector(center)) @ (rot.to_4x4() if rot else Matrix.Identity(4))
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=1.0,
                              matrix=m @ Matrix.Diagonal((*radii, 1.0)))


# --- repairs --------------------------------------------------------------------------------------

def delete_faces(o: bpy.types.Object, pred: Callable[[bmesh.types.BMFace], bool]) -> int:
    with world_bmesh(o) as bm:
        drop = [f for f in bm.faces if pred(f)]
        bmesh.ops.delete(bm, geom=drop, context="FACES")
        return len(drop)


def islands(bm: bmesh.types.BMesh) -> list[list[bmesh.types.BMFace]]:
    seen: set[bmesh.types.BMFace] = set()
    out = []
    for f in bm.faces:
        if f in seen:
            continue
        stack, comp = [f], []
        seen.add(f)
        while stack:
            c = stack.pop()
            comp.append(c)
            for e in c.edges:
                for g in e.link_faces:
                    if g not in seen:
                        seen.add(g)
                        stack.append(g)
        out.append(comp)
    return out


def orient_outward(o: bpy.types.Object, pred: Callable[[Vector], bool] | None = None) -> int:
    """Flip each consistently wound patch whose front is on the closed side.

    ``recalc_face_normals`` guesses per manifold region and gets it wrong where a shell joins another
    along a non-manifold edge. Here each patch votes: from its largest faces a ray leaves along the
    normal and one against it; the side that reaches open air more often is the outside.
    """
    flipped = 0
    with world_bmesh(o) as bm:
        bvh = BVHTree.FromBMesh(bm)
        todo = {f for f in bm.faces if pred is None or pred(f.calc_center_median())}
        while todo:
            f0 = todo.pop()
            stack, patch = [f0], [f0]
            while stack:
                for e in stack.pop().edges:
                    if len(e.link_faces) == 2 and e.is_contiguous:
                        for g in e.link_faces:
                            if g in todo:
                                todo.discard(g)
                                stack.append(g)
                                patch.append(g)
            vote = 0.0
            for f in sorted(patch, key=lambda f: -f.calc_area())[:40]:
                c = f.calc_center_median()
                hit = [bvh.ray_cast(c + n * 2e-4, n, 30.0)[0] is not None for n in (f.normal, -f.normal)]
                vote += f.calc_area() * (hit[0] - hit[1])
            if vote > 0.0:
                bmesh.ops.reverse_faces(bm, faces=patch)
                flipped += len(patch)
    return flipped


def boundary_loops(bm: bmesh.types.BMesh) -> list[list[bmesh.types.BMVert]]:
    left = {e for e in bm.edges if e.is_boundary}
    loops = []
    while left:
        e = left.pop()
        chain = [e.verts[0], e.verts[1]]
        while True:
            nxt = next((x for x in chain[-1].link_edges if x in left), None)
            if nxt is None:
                break
            left.discard(nxt)
            v = nxt.other_vert(chain[-1])
            if v is chain[0]:
                break
            chain.append(v)
        loops.append(chain)
    return loops


# --- people ---------------------------------------------------------------------------------------

CREW_MATERIALS = {
    "pilot_suit": ((0.115, 0.095, 0.062), 0.82), "leather": ((0.070, 0.036, 0.018), 0.55),
    "pilot_skin": ((0.55, 0.33, 0.22), 0.60), "harness": ((0.33, 0.30, 0.22), 0.80),
    "goggle_glass": ((0.03, 0.035, 0.04), 0.12),
}


def _mat(name: str) -> bpy.types.Material:
    found = next((m for m in bpy.data.materials if m.name.split(".")[0] == name), None)
    if found:
        return found
    rgb, rough = CREW_MATERIALS[name]
    return make_material(name, rgb, roughness=rough)


def crew_figure(name: str, seat, facing: float = 1.0, scale: float = 1.0,
                parent: bpy.types.Object | None = None, reach: float = 0.36,
                hand_z: float = 0.16) -> bpy.types.Object:
    """Seated airman in a leather helmet with goggles. ``seat``: hip point; facing +1 nose, -1 tail;
    hands at ``reach`` ahead of and ``hand_z`` above it."""
    sx, sy, sz = seat

    def p(x: float, y: float, z: float) -> tuple[float, float, float]:
        return (sx + x * scale * facing, sy + y * scale * facing, sz + z * scale)

    parts = []

    def part(mat: str, build: Callable[[bmesh.types.BMesh], None]) -> None:
        bm = bmesh.new()
        build(bm)
        parts.append(new_object(f"{name}_{mat}", bm, _mat(mat), smooth_deg=60))

    def suit(bm: bmesh.types.BMesh) -> None:
        k = scale
        add_loft(bm, [[p(a * math.cos(t), y0 + b * math.sin(t), z) for t in
                       (math.tau * i / 16 for i in range(16))]
                      for a, b, y0, z in ((.12, .09, .0, -.06), (.17, .12, .01, .06), (.17, .12, .0, .22),
                                          (.205, .12, -.01, .38), (.20, .10, -.02, .47), (.09, .07, -.01, .54))])
        for s in (-1, 1):
            add_tube(bm, [p(s * .19, -.01, .44), p(s * .245, .08, .24 + .5 * max(0.0, hand_z - .3)), p(s * .13, reach, hand_z)],
                     [.062 * k, .052 * k, .038 * k])
            add_tube(bm, [p(s * .09, .02, .0), p(s * .12, .42, .10), p(s * .11, .62, -.24)],
                     [.082 * k, .066 * k, .048 * k])

    def helmet(bm: bmesh.types.BMesh) -> None:
        add_ball(bm, p(0, -.012, .690), (.092 * scale, .108 * scale, .112 * scale))
        for s in (-1, 1):
            add_ball(bm, p(s * .088, -.005, .672), (.020 * scale, .034 * scale, .040 * scale), 10, 7)
            add_ball(bm, p(s * .13, reach + .02, hand_z + .005), (.040 * scale, .052 * scale, .034 * scale), 10, 7)

    part("pilot_suit", suit)
    part("leather", helmet)
    part("pilot_skin", lambda bm: (add_ball(bm, p(0, .032, .662), (.070 * scale, .078 * scale, .088 * scale)),
                                   add_tube(bm, [p(0, -.01, .52), p(0, .0, .62)], .052 * scale)))
    part("goggle_glass", lambda bm: [add_ball(bm, p(s * .034, .102, .700), (.028 * scale, .014 * scale, .022 * scale), 10, 7)
                                     for s in (-1, 1)])
    part("harness", lambda bm: [add_tube(bm, [p(s * .09, -.09, .50), p(s * .10, .10, .36), p(s * .07, .13, .10)],
                                         .013 * scale, 6) for s in (-1, 1)])
    fig = join_objects(parts, name, bpy.data.collections["Exterior"])
    if parent is not None:
        fig.parent = parent
        fig.matrix_parent_inverse = parent.matrix_world.inverted()
    return fig


# --- output ---------------------------------------------------------------------------------------

def painted_objects() -> list[bpy.types.Object]:
    return sorted((o for o in bpy.data.objects if o.type == "MESH" and o.data.polygons
                   and any(m and m.name.startswith("airframe") for m in o.data.materials)),
                  key=lambda o: o.name)


def triangles() -> int:
    return sum(len(p.vertices) - 2 for o in bpy.data.objects if o.type == "MESH" for p in o.data.polygons)


def render_shots(aircraft: str, spec: str) -> None:
    out = os.path.join(SCRATCH, aircraft)
    os.makedirs(out, exist_ok=True)
    for m in bpy.data.materials:
        if not m.use_nodes:
            continue
        nt = m.node_tree
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        outn = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
        if not bsdf or not outn or not m.name.startswith("airframe"):
            continue
        for ln in list(nt.links):
            if ln.to_node == bsdf:
                nt.links.remove(ln)
        bsdf.inputs["Base Color"].default_value = (0.36, 0.40, 0.36, 1)
        bsdf.inputs["Metallic"].default_value = 0.0
        bsdf.inputs["Roughness"].default_value = 0.55
        geo, mix, tr = (nt.nodes.new(t) for t in ("ShaderNodeNewGeometry", "ShaderNodeMixShader", "ShaderNodeBsdfTransparent"))
        nt.links.new(geo.outputs["Backfacing"], mix.inputs[0])
        nt.links.new(bsdf.outputs[0], mix.inputs[1])
        nt.links.new(tr.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], outn.inputs["Surface"])
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device, sc.cycles.samples, sc.cycles.transparent_max_bounces = "CPU", 24, 16
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 1100, 640, 100
    w = bpy.data.worlds.new("Preview")
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.75, 0.80, 0.88, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 0.7
    sc.world = w
    sun = bpy.data.objects.new("PreviewSun", bpy.data.lights.new("PreviewSun", "SUN"))
    sun.data.energy, sun.rotation_euler = 3.0, (0.7, 0.35, 0.5)
    cam = bpy.data.objects.new("PreviewCam", bpy.data.cameras.new("PreviewCam"))
    cam.data.angle = math.radians(38)
    sc.collection.objects.link(sun)
    sc.collection.objects.link(cam)
    sc.camera = cam
    for item in filter(None, (s.strip() for s in spec.split(";"))):
        name, nums = item.split(":")
        v = [float(x) for x in nums.split(",")]
        yaw, pitch, dist = math.radians(v[0]), math.radians(v[1]), v[2]
        tgt = Vector(v[3:6] if len(v) >= 6 else (0, -1.0, 0))
        d = Vector((math.sin(yaw) * math.cos(pitch), -math.cos(yaw) * math.cos(pitch), math.sin(pitch)))
        cam.location = tgt + d * dist
        cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(out, f"{name}.png")
        bpy.ops.render.render(write_still=True)
        print(f"[vvs] shot {sc.render.filepath}")


@contextmanager
def doors_apart(painted: Sequence[bpy.types.Object]) -> Iterator[bool]:
    """Undercarriage doors away from the airframe, for the occlusion bake: they are seen open and shut, and the
    texture must not keep the shadow of one pose. Yields False when there are no such doors."""
    doors = [o for o in painted if o.name.startswith(("GearDoors", "GearInnerDoor", "TailWheelDoors"))]
    if not any(o.name.startswith("GearInnerDoor") for o in doors):
        doors = []
    rest = [o.matrix_world.copy() for o in doors]
    for k, (o, m) in enumerate(zip(doors, rest)):
        o.matrix_world = Matrix.Translation((0, 0, -10.0 * (k + 1))) @ m
    bpy.context.view_layer.update()
    try:
        yield bool(doors)
    finally:
        for o, m in zip(doors, rest):
            o.matrix_world = m
        bpy.context.view_layer.update()


def finish(aircraft: str, args: argparse.Namespace, size: int = 4096, ao_size: int = 2048,
           ao_samples: int = 20, prefix: str | None = None, cache_dir: str | None = None) -> None:
    prefix = prefix or aircraft
    bpy.context.view_layer.update()
    for o in bpy.data.objects:  # glTF tangents need triangles or quads
        if o.type == "MESH" and any(len(p.vertices) > 4 for p in o.data.polygons):
            bm = bmesh.new()
            bm.from_mesh(o.data)
            bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
            bm.to_mesh(o.data)
            bm.free()
            o.data.update()
    painted = painted_objects()
    for o in painted:
        if "part_tag" not in o.data.attributes:
            raise RuntimeError(f"{o.name}: painted object without part_tag")
    print(f"[vvs] {aircraft}: {triangles()} triangles, {len(painted)} painted objects")
    if args.fast:
        os.makedirs(os.path.join(SCRATCH, aircraft), exist_ok=True)
        bpy.ops.export_scene.gltf(
            filepath=os.path.join(SCRATCH, aircraft, "fast.glb"), export_format="GLB", export_apply=False,
            export_yup=True, export_normals=True, export_materials="EXPORT", export_image_format="NONE")
        if args.shots:
            render_shots(aircraft, args.shots)
        return

    model = os.path.join(ROOT, "game/assets/aircraft", aircraft, "model")
    tex = os.path.join(model, "textures")
    cache = cache_dir or os.path.join(SCRATCH, aircraft, "skin_bake")
    pack_shared_uv_atlas(painted, margin=0.0022)
    bake_buffers_and_ao(painted, cache, tex, prefix, size=size, ao_size=ao_size, ao_samples=ao_samples)
    with doors_apart(painted) as apart:
        if apart:
            alone = os.path.join(cache, "doors_apart")
            bake_buffers_and_ao(painted, alone, tex, prefix, size=64, ao_size=ao_size, ao_samples=ao_samples)
            shutil.copyfile(os.path.join(alone, "ao_raw.png"), os.path.join(cache, "ao_raw.png"))
    skin = os.path.join(ROOT, "tools/blender", f"build_{aircraft}_skin.py")
    subprocess.check_call(["python3", skin, cache, tex])
    for img in bpy.data.images:
        if img.name.startswith(prefix):
            img.filepath = os.path.join(tex, os.path.basename(bpy.path.abspath(img.filepath)))
            img.reload()
    bpy.ops.outliner.orphans_purge(do_recursive=True)
    blend = os.path.join(ROOT, "art/aircraft", aircraft, f"{aircraft}.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend, compress=False)
    bpy.ops.file.make_paths_relative()
    bpy.ops.wm.save_mainfile()
    glb = os.path.join(model, f"{aircraft}_lod0.glb")
    export_aircraft_glb(glb)
    # Leave the extracted <id>_lod0_*.png alone: Godot rewrites one when its checksum in the .import
    # file differs, and never restores a deleted one whose checksum still matches.
    print(f"[vvs] WROTE {glb}")
    if args.shots:
        render_shots(aircraft, args.shots)
