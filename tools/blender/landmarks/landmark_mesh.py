"""Batch original landmark geometry into three material-preserving glTF meshes."""

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def material(name, color, roughness, metallic=0.0, *, double_sided=False):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_backface_culling = not double_sided
    mat.use_nodes = True
    shader = mat.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = mat.diffuse_color
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metallic
    return mat


class Mesh:
    def __init__(self):
        self.verts = []
        self.faces = []
        self.materials = {}
        self.slots = []
        self.smooth_faces = set()

    def add(self, verts, faces, mat):
        start = len(self.verts)
        self.verts.extend(verts)
        self.add_faces(start, faces, mat)

    def add_faces(self, start, faces, mat, *, smooth=False):
        slot = self.materials.setdefault(mat, len(self.materials))
        for face in faces:
            if smooth:
                self.smooth_faces.add(len(self.faces))
            self.faces.append(tuple(start + i for i in face))
            self.slots.append(slot)

    def prism(self, lower, upper, mat):
        n = len(lower)
        self.add([*lower, *upper], [tuple(reversed(range(n))), tuple(range(n, 2*n)),
                 *((i, (i+1) % n, (i+1) % n+n, i+n) for i in range(n))], mat)

    def block(self, x, y, z, width, length, height, mat, *, top=None):
        def ring(z, w, l):
            return [(x+dx*w/2, y+dy*l/2, z) for dx, dy in
                    ((-1,-1), (1,-1), (1,1), (-1,1))]

        w, l = top or (width, length)
        self.prism(ring(z, width, length), ring(z+height, w, l), mat)

    def beam(self, a, b, width, mat, *, depth=None, sides=4, end_width=None):
        a, b = Vector(a), Vector(b)
        axis = (b-a).normalized()
        u = Vector((-axis.y, axis.x, 0)).normalized()
        if not u.length:
            u = Vector((1, 0, 0))
        v = axis.cross(u)
        depth = depth or width

        def ring(p, scale):
            if sides == 4:
                return [p + scale*(u*x*width/2 + v*y*depth/2)
                        for x, y in ((-1,-1), (1,-1), (1,1), (-1,1))]
            return [p + scale*(u*math.cos(t)*width/2 + v*math.sin(t)*depth/2)
                    for t in (math.tau*i/sides for i in range(sides))]

        self.prism(ring(a, 1), ring(b, (end_width or width)/width), mat)

    def finish(self, name, size):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata([(x/size[0], y/size[1], z) for x, y, z in self.verts],
                         [], self.faces)
        for mat in self.materials:
            mesh.materials.append(mat)
        for face, slot in zip(mesh.polygons, self.slots):
            face.material_index = slot
            face.use_smooth = face.index in self.smooth_faces
        if mesh.validate(verbose=True):
            raise ValueError(f"{name}: invalid authored mesh")
        mesh.update()
        mesh.calc_loop_triangles()
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.collection.objects.link(obj)
        return len(mesh.loop_triangles)


def export(default_id, size, build, *, grade=None):
    root = Path(__file__).resolve().parents[3]
    args = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
    out = Path(args[0]) if args else root / "game/assets/landmarks" / f"{default_id}.glb"
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    counts = []
    for lod in range(3):
        mesh = Mesh()
        build(mesh, lod)
        counts.append(mesh.finish(f"LOD{lod}", size))
    if not 0 < counts[2] < counts[1] < counts[0] < 150_000:
        raise ValueError(f"{default_id}: invalid LOD triangle counts {counts}")
    if grade is not None:
        marker = bpy.data.objects.new("Grade", None)
        marker.location = (grade[0]/size[0], grade[1]/size[1], 0)
        bpy.context.collection.objects.link(marker)
    bpy.ops.export_scene.gltf(filepath=str(out), export_format="GLB",
                             export_animations=False, export_cameras=False)
    print(f"{default_id}: LOD0/1/2 {counts} triangles; {out.stat().st_size} bytes; no textures")
