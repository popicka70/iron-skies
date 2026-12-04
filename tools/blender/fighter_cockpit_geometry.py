"""Mesh and atlas primitives for cockpit-only fighter GLBs."""

import math
from pathlib import Path

import bpy
from mathutils import Vector

from aircraft_common import (
    box, cylinder, cylinder_between, export_glb, image_material, join_cockpit_meshes,
    material, mesh_object, new_collection, reset_scene, tube_from_points,
)
from build_spitfire_cockpit import bake_contact_ao
from fighter_dial_atlas import CELL, COLS, SIZE, slots


class Cockpit:
    def __init__(self, aircraft, atlas):
        reset_scene()
        self.group = new_collection("HeroCockpit")
        self.live = []
        self.covers = []
        self.slots = slots(aircraft)
        self.mat = {
            "panel": material("CockpitCrackle", (.029, .032, .030), .67),
            "blind": material("CockpitBlind", (.018, .020, .019), .74),
            "paint": material("CockpitRlm66", (.087, .094, .096), .56, .12),
            "frame": material("CockpitRlm66Frame", (.066, .073, .074), .48, .24),
            "black": material("CockpitBakelite", (.035, .028, .023), .52),
            "steel": material("CockpitSteel", (.25, .26, .24), .36, .74),
            "zinc": material("CockpitFasteners", (.24, .24, .21), .46, .52),
            "brass": material("CockpitBrass", (.31, .19, .070), .45, .64),
            "oxide": material("CockpitBrownPrimer", (.133, .060, .039), .56, .26),
            "red": material("CockpitRed", (.41, .033, .018), .44),
            "yellow": material("CockpitYellow", (.68, .39, .027), .51),
            "blue": material("CockpitBlue", (.032, .18, .24), .53),
            "leather": material("CockpitLeather", (.074, .054, .035), .86),
            "webbing": material("CockpitWebbing", (.31, .26, .15), .92, double_sided=True),
            "rubber": material("CockpitRubber", (.022, .025, .023), .84),
            "ink": material("CockpitNeedle", (.75, .70, .52), .56),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("CockpitDialAtlas", atlas, roughness=.76),
        }

    def mesh(self, name, verts, faces, mat, smooth=False):
        return mesh_object(name, verts, faces, self.group, self.mat[mat], smooth=smooth)

    @staticmethod
    def bevel(obj, width, segments=3):
        if width:
            mod = obj.modifiers.new("Machined edges", "BEVEL")
            mod.width, mod.segments = width, segments
        return obj

    def box(self, name, xyz, size, mat, edge=.003, rotation=(0, 0, 0)):
        return self.bevel(box(name, xyz, size, self.group, self.mat[mat], rotation), edge)

    def tube(self, name, points, radius, mat, resolution=2):
        return tube_from_points(name, points, radius, self.group, self.mat[mat], resolution)

    def rod(self, name, start, end, r, mat, n=24):
        return cylinder_between(name, start, end, r, self.group, self.mat[mat], vertices=n)

    def disk(self, name, xyz, r, depth, mat, n=32, axis=(0, 1, 0)):
        return cylinder(name, xyz, r, depth, self.group, self.mat[mat], axis=axis, vertices=n)

    def plate(self, name, xz, y, depth, mat, edge=.003):
        n = len(xz)
        faces = [tuple(range(n)), tuple(range(2*n-1, n-1, -1))]
        faces += [(i, n+i, n+(i+1) % n, (i+1) % n) for i in range(n)]
        return self.bevel(self.mesh(name, [(x, y+off, z) for off in (0, depth) for x, z in xz],
                                    faces, mat), edge)

    def strip(self, name, a, b, width, depth, mat):
        a, b = Vector(a), Vector(b)
        obj = self.box(name, (a+b)/2, (width, (b-a).length, depth), mat, min(width, depth)*.24)
        obj.rotation_mode = "QUATERNION"
        obj.rotation_quaternion = (b-a).to_track_quat("Y", "Z")
        return obj

    def screw(self, p, r=.0038, axis=(0, -1, 0), mat="zinc"):
        self.bevel(self.disk("Screw head", p, r, .0026, mat, 10, axis), .0006, 1)
        n = Vector(axis).normalized()
        along = n.cross(Vector((.825, .38, .32))).normalized()
        center = Vector(p) + n*.0014
        self.rod("Recessed slot", center-along*r*.62, center+along*r*.62, .00042, "black", 4)

    def skin(self, name, rings, mat, thickness=0, smooth=True):
        n = len(rings[0])
        obj = self.mesh(name, [v for ring in rings for v in ring],
                        [(i*n+j, i*n+j+1, (i+1)*n+j+1, (i+1)*n+j)
                         for i in range(len(rings)-1) for j in range(n-1)], mat, smooth)
        if thickness:
            mod = obj.modifiers.new("Skin gauge", "SOLIDIFY")
            mod.thickness, mod.offset = thickness, 0
        return obj

    @staticmethod
    def circle(r, y=0, segments=48):
        return [(r*math.cos(math.tau*i/segments), y, r*math.sin(math.tau*i/segments))
                for i in range(segments)]

    def uv(self, name, u, v):
        i = self.slots[name]
        return (((i % COLS)*CELL + 2 + (CELL-4)*u)/SIZE,
                1-((i // COLS)*CELL + 2 + (CELL-4)*(1-v))/SIZE)

    def badge(self, name, corners):
        obj = self.mesh(name, corners, [(0, 1, 2, 3)], "dial")
        uv = obj.data.uv_layers.new().data
        for i, (u, v) in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
            uv[i].uv = self.uv(name, u, v)

    def pane(self, name, corners):
        obj = self.mesh(name, corners, [(0, 1, 2, 3)], "glass")
        uv = obj.data.uv_layers.new().data
        for i, point in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
            uv[i].uv = point
        self.live.append(obj)

    def face(self, name, xyz, r, tile=None):
        verts = self.circle(r)
        obj = self.mesh(name, verts, [tuple(range(len(verts)))], "dial" if tile else "panel")
        obj.location = xyz
        uv = obj.data.uv_layers.new().data
        for i, (x, _, z) in enumerate(verts):
            u, v = .5+.5*x/r, .5+.5*z/r
            uv[i].uv = self.uv(tile, u, v) if tile else (u, v)
        return obj

    def needle(self, name, xyz, r, width=.0017):
        outline = [(-width, -.23*r), (width, -.23*r), (width, .54*r),
                   (0, .94*r), (-width, .54*r)]
        obj = self.mesh(name, [(x, 0, z) for x, z in outline], [tuple(range(len(outline)))], "ink")
        obj.location = xyz
        self.live.append(obj)

    def instrument(self, name, x, y, z, r, action=None):
        profile = [(1.13, .004), (1.13, -.005), (1.09, -.009), (1.055, -.013),
                   (1.00, -.014), (.92, -.010), (.89, -.003)]
        n = 32
        verts = [(x+vx, yy, z+vz) for rr, off in profile for vx, yy, vz in self.circle(rr*r, y+off, n)]
        obj = self.mesh(f"{name} bezel", verts,
                        [(i*n+j, i*n+(j+1) % n, (i+1)*n+(j+1) % n, (i+1)*n+j)
                         for i in range(len(profile)-1) for j in range(n)], "black", True)
        obj.data.materials.append(self.mat["steel"])
        for poly in list(obj.data.polygons)[2*n:3*n]:
            poly.material_index = 1
        self.face(f"{name} dial", (x, y-.004, z), .96*r, name)
        self.covers.append(self.face(f"{name} glass", (x, y-.016, z), .91*r))
        for dx in (-.79, .79):
            self.screw((x+dx*r, y-.004, z-.78*r), .0025)
        if action == "horizon":
            self.live.append(self.face("HorizonBall", (x, y-.008, z), .80*r))
        elif action == "card":
            self.live.append(self.face("DirectionCard", (x, y-.008, z), .79*r, "Compass"))
            self.box("Lubber index", (x, y-.012, z+r*.69), (.002, .003, .010), "ink", .0005)
        elif action:
            self.needle("Needle"+name, (x, y-.010, z), .92*r)
            self.disk("Pointer boss", (x, y-.012, z), .0038, .002, "black", 14)

    def export(self, output: Path):
        for obj in self.covers:
            obj.data.materials[0] = self.mat["glass"]
        self.live.append(join_cockpit_meshes("GaugeGlazing", self.covers, self.group))
        for obj in list(self.group.objects):
            bpy.context.view_layer.objects.active = obj
            for mod in list(obj.modifiers):
                bpy.ops.object.modifier_apply(modifier=mod.name)
        structure = join_cockpit_meshes(
            "CockpitStructure",
            [o for o in self.group.objects if o not in self.live],
            self.group,
        )
        bake_contact_ao(structure)
        triangles = 0
        surfaces = 0
        for obj in self.group.objects:
            obj.data.calc_loop_triangles()
            triangles += len(obj.data.loop_triangles)
            surfaces += len(obj.data.materials)
        print(f"Cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        export_glb(str(output), list(self.group.objects))
