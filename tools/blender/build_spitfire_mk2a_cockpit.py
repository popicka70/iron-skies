"""Build the showcase Spitfire Mk IIa (1940, Merlin XII) hero cockpit GLB.

Refitted directly to the spitfire-mk2a_lod0.glb exterior Canopy and
FuselageCenter geometry so all glazing and frame extrusions hug the exterior
canopy within millimetres while keeping every live gauge/lever/part binding in
SpitfireCockpit.cs intact. Includes authentic Battle of Britain 1940 Mk IIa
deltas (Coffman cartridge starter, Merlin XII +12 lb boost scale, 8x .303 /
TR.9D placards). 100% original geometry (Protected, ADR-0015).

See docs/aircraft-playbook.md section 7 and docs/specs/0016-photoreal-cockpits.md.
"""

import argparse
import math
import os
import subprocess
import sys
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aircraft_common import (
    box, cylinder, cylinder_between, export_glb, image_material, join_cockpit_meshes,
    material, mesh_object, new_collection, reset_scene, tube_from_points,
)
from spitfire_mk2a_dial_atlas import (CELL, CHASSIS_LAMP_WINDOWS, COLS, FACE_ASPECTS, PLACARD_ASPECTS, SIZE,
                                      SLOTS)
import mk2_sight
from cockpit_card_audit import audit_cards, create_card, pilot_eye_blender, placard_band


def _exterior_bvh(names: tuple[str, ...], exterior_path: Path) -> BVHTree:
    """World-space BVH of the named meshes of the currently imported exterior."""
    objs = [obj for obj in (bpy.data.objects.get(name) for name in names)
            if obj is not None and obj.type == "MESH"]
    if not objs:
        raise RuntimeError(f"Exterior {exterior_path} missing all of {names}")
    verts: list[Vector] = []
    tris: list[tuple[int, int, int]] = []
    offset = 0
    for obj in objs:
        mesh = obj.data
        mesh.calc_loop_triangles()
        verts.extend(obj.matrix_world @ v.co for v in mesh.vertices)
        tris.extend((t.vertices[0] + offset, t.vertices[1] + offset, t.vertices[2] + offset) for t in mesh.loop_triangles)
        offset += len(mesh.vertices)
    return BVHTree.FromPolygons(verts, tris, all_triangles=True)


def load_exterior_bvhs(exterior_path: Path) -> tuple[BVHTree, BVHTree]:
    """Import exterior LOD0 briefly; return the Canopy and the fuselage-skin BVHs."""
    reset_scene()
    result = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in result:
        raise RuntimeError(f"Could not import exterior {exterior_path}: {result}")
    canopy = _exterior_bvh(("Canopy", "CanopyHoodGlass"), exterior_path)
    fuselage = _exterior_bvh(("FuselageFront", "FuselageCenter", "FuselageRear"), exterior_path)
    return canopy, fuselage


def snap_to_bvh(point, bvh: BVHTree) -> Vector:
    loc, _, _, _ = bvh.find_nearest(Vector(point))
    return Vector(loc) if loc is not None else Vector(point)


def sample_canopy_ring(y: float, bvh: BVHTree, count: int = 97, base_z: float = 0.497) -> list[tuple[float, float, float]]:
    """Sample a symmetric starboard-to-port cross-section directly on the exterior Canopy."""
    origin = Vector((0.0, y, base_z + 0.008))
    ring: list[Vector] = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        # Endpoint sill rails sit right on the canopy base edge
        if i == 0:
            p = snap_to_bvh((0.36, y, base_z), bvh)
            ring.append(Vector((abs(p.x), y, p.z)))
            continue
        if i == count - 1:
            p = snap_to_bvh((-0.36, y, base_z), bvh)
            ring.append(Vector((-abs(p.x), y, p.z)))
            continue
        direction = Vector((math.cos(theta), 0.0, math.sin(theta))).normalized()
        hit, _, _, _ = bvh.ray_cast(origin, direction, 1.0)
        if hit is not None:
            ring.append(Vector((hit.x, y, hit.z)))
        else:
            guess = origin + direction * 0.35
            p = snap_to_bvh((guess.x, y, guess.z), bvh)
            ring.append(Vector((p.x, y, p.z)))
    # Enforce exact left-right symmetry and snap every vertex onto the canopy surface
    half = count // 2
    sym: list[tuple[float, float, float]] = [(0.0, 0.0, 0.0)] * count
    for i in range(half):
        a = ring[i]
        b = ring[count - 1 - i]
        x = 0.5 * (abs(a.x) + abs(b.x))
        z = 0.5 * (a.z + b.z)
        p_pos = snap_to_bvh((x, y, z), bvh)
        sym[i] = (abs(p_pos.x), p_pos.y, p_pos.z)
        sym[count - 1 - i] = (-abs(p_pos.x), p_pos.y, p_pos.z)
    mid = snap_to_bvh((0.0, y, ring[half].z), bvh)
    sym[half] = (0.0, mid.y, mid.z)
    return sym


def bake_contact_ao(obj, occluder_bvh=None):
    """Pack short-range hemisphere visibility in UV2.x, independent of atlas UVs."""
    data = obj.data
    data.calc_loop_triangles()
    mw = obj.matrix_world
    rot = mw.to_3x3().normalized()
    if occluder_bvh is None:
        bvh = BVHTree.FromPolygons([mw @ v.co for v in data.vertices],
                                   [t.vertices for t in data.loop_triangles], all_triangles=True)
    else:
        bvh = occluder_bvh
    samples = []
    for i in range(16):
        z = math.sqrt((i + .5) / 16)
        r = math.sqrt(1 - z * z)
        phi = i * 2.39996323
        samples.append((r * math.cos(phi), r * math.sin(phi), z))
    values = []
    for v in data.vertices:
        normal = (rot @ v.normal)
        if normal.length_squared < 1e-8:
            values.append(1.0)
            continue
        normal.normalize()
        tangent = normal.cross(Vector((0, 0, 1) if abs(normal.z) < .8 else (0, 1, 0))).normalized()
        bitangent = normal.cross(tangent)
        origin = (mw @ v.co) + normal * .0015
        obscured = 0.0
        for x, y, z in samples:
            _, _, _, distance = bvh.ray_cast(origin, x * tangent + y * bitangent + z * normal, .115)
            if distance is not None:
                obscured += 1.0 - distance / .115
        values.append(1.0 - .60 * obscured / len(samples))
    uv = data.uv_layers.new(name="ContactAO", do_init=False).data
    for loop in data.loops:
        uv[loop.index].uv = (values[loop.vertex_index], .5)


def build(atlas: str, output: Path, exterior: Path):
    canopy_bvh, fuselage_bvh = load_exterior_bvhs(exterior)

    reset_scene()
    collection = new_collection("HeroCockpit")
    panel = material("CockpitCrackle", (.038, .041, .039), .56)
    blind = material("CockpitBlind", (.026, .029, .027), .62)
    paint = material("CockpitPaint", (.148, .158, .105), .54, .12)
    rail = material("CockpitFrame", (.118, .128, .088), .36, .26)
    flange = material("CockpitFrameFlange", (.056, .063, .044), .34, .30)
    black = material("CockpitBakelite", (.034, .030, .027), .38)
    bakelite_brown = material("CockpitBakeliteBrown", (.062, .030, .017), .38)
    alloy = material("CockpitAlloy", (.42, .44, .41), .32, .76)
    steel = material("CockpitSteel", (.32, .34, .31), .34, .74)
    silver = material("CockpitFasteners", (.28, .29, .26), .40, .62)
    brass = material("CockpitBrass", (.34, .21, .072), .42, .68)
    red = material("CockpitRed", (.34, .026, .014), .44)
    seat = material("CockpitResin", (.145, .056, .028), .46)
    pad = material("CockpitLeather", (.038, .026, .019), .68)
    webbing = material("CockpitWebbing", (.30, .24, .128), .88, double_sided=True)
    rubber = material("CockpitRubber", (.028, .030, .025), .80)
    ink = material("CockpitNeedle", (.84, .80, .62), .55)
    buff = material("CockpitBall", (.74, .65, .44), .44)
    glass = material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True)
    gauge_glass = material("CockpitGaugeGlass", (.60, .70, .69), .21, alpha=.065, double_sided=True)
    dial = image_material("CockpitDialAtlas", atlas, roughness=.68)
    live = []
    animated_specs = []

    def mesh(name, verts, faces, mat, smooth=False):
        return mesh_object(name, verts, faces, collection, mat, smooth=smooth)

    def smooth_shade(obj):
        for poly in obj.data.polygons:
            poly.use_smooth = True
        return obj

    def bevel(obj, width, segments=3):
        mod = obj.modifiers.new("Machined edges", "BEVEL")
        mod.width, mod.segments = width, segments
        return obj

    def skin_thickness(obj, thickness):
        mod = obj.modifiers.new("Skin thickness", "SOLIDIFY")
        mod.thickness = thickness
        mod.offset = 0

    def block(name, pos, size, mat, edge=.003, rotation=(0, 0, 0)):
        return bevel(box(name, pos, size, collection, mat, rotation), edge)

    def smooth_block(name, pos, size, mat, edge=.003, segments=5, rotation=(0, 0, 0)):
        obj = bevel(box(name, pos, size, collection, mat, rotation), edge, segments=segments)
        return smooth_shade(obj)

    def pipe(name, points, radius, mat, resolution=1):
        return tube_from_points(name, points, radius, collection, mat, resolution)

    def smooth_pipe(name, points, radius, mat, resolution=5):
        return smooth_shade(tube_from_points(name, points, radius, collection, mat, resolution))

    def rod(name, a, b, radius, mat, sides=16):
        return cylinder_between(name, a, b, radius, collection, mat, vertices=sides)

    def disk(name, x, y, z, r, depth, mat, n=28):
        return cylinder(name, (x, y, z), r, depth, collection, mat, axis=(0, 1, 0), vertices=n)

    def smooth_disk(name, x, y, z, r, depth, mat, n=36, edge=.0025):
        return smooth_shade(bevel(disk(name, x, y, z, r, depth, mat, n), edge, segments=3))

    def build_pleated_boot(name, cx, cy, z0, z1, r_base, r_top, mat):
        """Sculpted pleated rubber/leather bellows gaiter around the control column base."""
        n_rad = 36
        n_rings = 17
        rings_v = []
        for i in range(n_rings):
            t = i / (n_rings - 1)
            z = z0 + (z1 - z0) * t
            # Smooth square-to-round transition at the base flange + 4 organic bellows pleats!
            base_r = r_base * (1.0 - t) ** 0.72 + r_top * (1.0 - (1.0 - t) ** 0.72)
            pleat = 0.0085 * math.sin(t * math.pi * 7.0) * math.sin(t * math.pi)
            r_mean = max(r_top * 0.96, base_r + pleat)
            sq = (1.0 - t) ** 1.6  # softly squarish near mounting flange, circular at column collar
            ring = []
            for j in range(n_rad):
                a = math.tau * j / n_rad
                ca, sa = math.cos(a), math.sin(a)
                # Superellipse blend near base
                s_rad = 1.0 / ((abs(ca) ** 3.2 + abs(sa) ** 3.2) ** (1.0 / 3.2))
                rr = r_mean * ((1.0 - sq) + sq * s_rad * 0.96)
                # Subtle organic leather crease modulation
                rr *= 1.0 + 0.015 * math.sin(a * 4.0 + t * 5.0) * math.sin(t * math.pi)
                ring.append((cx + rr * ca, cy + rr * sa, z))
            rings_v.append(ring)
        verts = [p for ring in rings_v for p in ring]
        faces = [
            (i * n_rad + j, i * n_rad + (j + 1) % n_rad, (i + 1) * n_rad + (j + 1) % n_rad, (i + 1) * n_rad + j)
            for i in range(n_rings - 1) for j in range(n_rad)
        ]
        faces.append(tuple(range(n_rad - 1, -1, -1)))
        faces.append(tuple((n_rings - 1) * n_rad + j for j in range(n_rad)))
        return mesh(name, verts, faces, mat, smooth=True)

    def build_spade_ring(name, cy, cz, r_major, r_minor, mat):
        """High-resolution smooth Spitfire Mk IX spade grip torus with subtle wrapped hand-hold swells."""
        n_u = 64
        n_v = 20
        verts = []
        for i in range(n_u):
            u = math.tau * i / n_u
            cu, su = math.cos(u), math.sin(u)
            # Subtle wrapped-cord grip swell on left & right palm holds (|cos(u)| near 1)
            grip_swell = 1.0 + 0.14 * (cu ** 4) + 0.035 * (cu ** 4) * math.sin(u * 24.0)
            rm = r_minor * grip_swell
            for j in range(n_v):
                v = math.tau * j / n_v
                cv, sv = math.cos(v), math.sin(v)
                x = (r_major + rm * cv) * cu
                z = cz + (r_major + rm * cv) * su
                y = cy + rm * sv
                verts.append((x, y, z))
        faces = [
            (i * n_v + j, ((i + 1) % n_u) * n_v + j, ((i + 1) % n_u) * n_v + (j + 1) % n_v, i * n_v + (j + 1) % n_v)
            for i in range(n_u) for j in range(n_v)
        ]
        return mesh(name, verts, faces, mat, smooth=True)

    def build_smooth_knob(name, cx, cy, cz, rx, ry, rz, mat):
        """Smooth sculpted ergonomic Bakelite/enamel control lever grip (zero flat facets)."""
        n_u = 28
        n_v = 14
        verts = []
        for i in range(n_v):
            phi = -math.pi * 0.5 + math.pi * i / (n_v - 1)
            cp, sp = math.cos(phi), math.sin(phi)
            # Slightly flattened barrel/pill profile authentic to RAF throttle/mixture knobs
            sy = math.copysign(abs(sp) ** 0.72, sp)
            cr = (abs(cp) ** 0.72)
            for j in range(n_u):
                th = math.tau * j / n_u
                verts.append((cx + rx * cr * math.cos(th), cy + ry * sy, cz + rz * cr * math.sin(th)))
        faces = [
            (i * n_u + j, i * n_u + (j + 1) % n_u, (i + 1) * n_u + (j + 1) % n_u, (i + 1) * n_u + j)
            for i in range(n_v - 1) for j in range(n_u)
        ]
        return mesh(name, verts, faces, mat, smooth=True)

    def plate(name, xz, y, thickness, mat):
        n = len(xz)
        obj = mesh(name, [(x, y + off, z) for off in (0, thickness) for x, z in xz],
                   [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))] +
                   [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)], mat)
        return bevel(obj, .003)

    def circular(r, y, n=48):
        return [(r * math.cos(math.tau * i / n), y, r * math.sin(math.tau * i / n)) for i in range(n)]

    def atlas_uv(slot, u, v):
        tile = CELL - 4
        return (((slot % COLS) * CELL + 2 + tile * u) / SIZE,
                1 - ((slot // COLS) * CELL + 2 + tile * (1 - v)) / SIZE)

    def band_uv(key, u, v):
        """Atlas UV of plate fraction (u, v) inside the aspect-true band painted for `key`."""
        aspect = PLACARD_ASPECTS.get(key) or FACE_ASPECTS.get(key) or 1.0
        u0, v0, u1, v1 = placard_band(aspect)
        return atlas_uv(SLOTS[key], u0 + (u1 - u0) * u, v0 + (v1 - v0) * v)

    def atlas_card(name, key, pts, corner_uvs=((0, 0), (1, 0), (1, 1), (0, 1))):
        """Planar atlas quad with its authored winding kept (cockpit_card_audit.create_card)."""
        return create_card(collection, name, pts, [(0, 1, 2, 3)], dial,
                           lambda vi: band_uv(key, *corner_uvs[vi]))

    def rim(name, x, y, z, r, bezel_mat=None, slim=False):
        """Machined/moulded instrument bezel with outer mounting collar, bevelled barrel,
        and inner recess (zero floating dials). Small 2.25-in wartime engine gauges
        (Boost, Oil Temp, Coolant Temp per AP 1565J Fig. 1 / FOF / Kbely) use a slim,
        low-profile phenolic Bakelite bezel instead of the deep 3.25-in flight case."""
        bmat = bezel_mat or black
        if slim:
            profile = [
                (1.055, .006), (1.055, .000), (1.045, -.0025), (1.022, -.0070),
                (.988, -.0082), (.946, -.0078), (.912, -.0050), (.898, .001),
            ]
        else:
            profile = [
                (1.11, .014), (1.11, .001), (1.065, -.004), (1.035, -.011),
                (.995, -.0135), (.925, -.012), (.885, -.0075), (.865, .003),
            ]
        n = 40
        verts = [(x + vx, yy, z + vz) for rr, off in profile for vx, yy, vz in circular(rr * r, y + off, n)]
        obj = mesh(name, verts,
                   [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
                    for i in range(len(profile) - 1) for j in range(n)], bmat, smooth=True)
        # Subtle worn metallic inner bevel highlight on black flight bezels
        if bmat == black:
            obj.data.materials.append(steel)
            for poly in list(obj.data.polygons)[3 * n:4 * n]:
                poly.material_index = 1

    def face(name, x, y, z, r, slot=None):
        verts = circular(r, 0)
        obj = mesh(name, verts, [tuple(range(len(verts)))], dial if slot is not None else panel)
        obj.location = x, y, z
        uv = obj.data.uv_layers.new().data
        for loop in obj.data.loops:
            vx, _, vz = verts[loop.vertex_index]
            u, v = .5 + .5 * vx / r, .5 + .5 * vz / r
            uv[loop.index].uv = (u, v) if slot is None else atlas_uv(slot, u, v)
        return obj

    def placard(key, x, y, z, width, height):
        block(key + " plate", (x, y + .003, z), (width + .005, .004, height + .004), steel, .001)
        atlas_card(key, key, [(x - width / 2, y, z - height / 2), (x + width / 2, y, z - height / 2),
                              (x + width / 2, y, z + height / 2), (x - width / 2, y, z + height / 2)])

    def placard_side(key, x, y, z, length_y, height_z, normal_x=1.0):
        """Air Ministry riveted stencil plate mounted flush on a port (+X) or starboard (-X) console."""
        nx = 1.0 if normal_x >= 0 else -1.0
        block(key + " plate", (x - nx * .0025, y, z), (.004, length_y + .004, height_z + .004), steel, .001)
        hy, hz = length_y * 0.5, height_z * 0.5
        if nx > 0:
            # Port wall facing +X (pilot looks left: aft -Y is screen-left, forward +Y screen-right)
            pts = [(x, y - hy, z - hz), (x, y + hy, z - hz), (x, y + hy, z + hz), (x, y - hy, z + hz)]
        else:
            # Starboard wall facing -X (pilot looks right: forward +Y is screen-left, aft -Y screen-right)
            pts = [(x, y + hy, z - hz), (x, y - hy, z - hz), (x, y - hy, z + hz), (x, y + hy, z + hz)]
        atlas_card(key + " label", key, pts)

    def placard_floor(key, x, y, z, width_x, length_y):
        """Air Ministry stencil plate mounted flush on footboard facing upward (+Z)."""
        block(key + " plate", (x, y, z - .002), (width_x + .004, length_y + .004, .003), steel, .001)
        hx, hy = width_x * 0.5, length_y * 0.5
        pts = [(x - hx, y - hy, z), (x + hx, y - hy, z), (x + hx, y + hy, z), (x - hx, y + hy, z)]
        atlas_card(key + " label", key, pts)

    def needle(name, x, y, z, r, wide=.002):
        outline = [(-wide, -.21 * r), (wide, -.21 * r), (wide, .54 * r), (0, .90 * r), (-wide, .54 * r)]
        obj = mesh(name, [(a, 0, b) for a, b in outline], [tuple(range(len(outline)))], ink)
        obj.location = x, y, z
        live.append(obj)
        return obj

    def screw(x, y, z, r=.0034):
        disk("Screw", x, y, z, r, .0026, silver, 10)
        block("Screw slot", (x, y - .0016, z), (1.22 * r, .0007, .00065), black, edge=.00018,
              rotation=(0, x * 83 + z * 37, 0))

    def rivet(name, p, normal, radius, mat):
        x, y, z = p
        axis = Vector(normal).normalized()
        u = axis.cross(Vector((0, 1, 0)) if abs(axis.y) < .9 else Vector((1, 0, 0))).normalized()
        v = axis.cross(u)
        rings = [(1.0, 0), (.82, .34), (.36, .52)]
        n = 8
        verts = [Vector((x, y, z)) + radius * (h * axis + r * (math.cos(a) * u + math.sin(a) * v))
                 for r, h in rings for a in (math.tau * i / n for i in range(n))]
        return mesh(name, verts, [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
                                  for i in range(len(rings) - 1) for j in range(n)]
                    + [tuple((len(rings) - 1) * n + i for i in range(n))], mat, smooth=True)

    def strip(name, ends, width, height, mat):
        a, b = map(Vector, ends)
        obj = block(name, (a + b) / 2, (width, (b - a).length, height), mat, min(width, height) * .23)
        obj.rotation_mode = "QUATERNION"
        obj.rotation_quaternion = (b - a).to_track_quat("Y", "Z")
        return obj

    def swept_section(name, points, profile_2d, inward_fn, mat, split_deg=32.0,
                      flange_mat=None, flange_edges=()):
        """Sweep a crisp flat-faced/chamfered 2D structural profile along a 3D polyline.

        profile_2d: list of (u, v) where u is lateral flange width and +v points
        inward toward the cockpit interior (so the extrusion hugs the inside of
        the canopy glass cleanly with flat structural faces, never round tubes).
        Optional flange_mat + flange_edges assign a darker painted-metal inner
        flange material to selected profile segment indices.
        """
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
            (i * n_prof + j, i * n_prof + (j + 1) % n_prof,
             (i + 1) * n_prof + (j + 1) % n_prof, (i + 1) * n_prof + j)
            for i in range(n_pts - 1) for j in range(n_prof)
        ]
        faces.append(tuple(range(n_prof - 1, -1, -1)))
        base_last = (n_pts - 1) * n_prof
        faces.append(tuple(base_last + j for j in range(n_prof)))
        obj = mesh_object(name, verts, faces, collection, mat, smooth=True, split_angle_deg=split_deg)
        if flange_mat is not None and flange_edges:
            obj.data.materials.append(flange_mat)
            flange_set = set(flange_edges)
            n_strip = (n_pts - 1) * n_prof
            for idx, poly in enumerate(obj.data.polygons):
                if idx < n_strip and (idx % n_prof) in flange_set:
                    poly.material_index = 1
        return obj

    # -----------------------------------------------------------------------
    # Sidewall contour fitted cleanly inside MH434 FuselageCenter & Canopy sill
    # Keeps lower/mid bay generous (<0.358 inside intrusion_box) so all 15
    # panel gauges have an unobstructed sightline from the pilot eye.
    # -----------------------------------------------------------------------
    def wall_x(y: float, z: float) -> float:
        h = max(0.0, min(1.0, (z - 0.30) / 0.196))
        belly = 0.356 - 0.024 * max(0.0, -0.30 - y)
        sill = 0.344 - 0.080 * max(0.0, y + 0.18) - 0.030 * max(0.0, -0.25 - y)
        sill = min(sill, belly)
        return belly + (sill - belly) * (h ** 2.4)

    # -----------------------------------------------------------------------
    # AP 1565J instrument bulkhead, riveted green upper/lower arches, bolted
    # sight crossbar, & arched-crest shock-mounted blind-flying six-pack
    # -----------------------------------------------------------------------
    arch = [(-.354, .197), (.354, .197), (.346, .348), (.304, .455), (.252, .530),
            (.184, .582), (.100, .604), (0, .609), (-.100, .604), (-.184, .582),
            (-.252, .530), (-.304, .455), (-.346, .348)]
    plate("Instrument bulkhead", arch, .583, .032, panel)

    # Riveted RAF Interior Grey-Green upper windscreen bulkhead brow arch (FOF/AP 1565J)
    brow_outer = [(-.308, .456), (-.258, .534), (-.188, .588), (-.102, .610), (0, .616),
                  (.102, .610), (.188, .588), (.258, .534), (.308, .456)]
    brow_inner = [(-.286, .456), (-.236, .518), (-.172, .564), (-.092, .584), (0, .590),
                  (.092, .584), (.172, .564), (.236, .518), (.286, .456)]
    plate("Upper bulkhead green arch", brow_outer + list(reversed(brow_inner)), .574, .016, paint)
    for bx, bz in brow_outer[1:-1]:
        rivet("Upper arch rivet", (bx * 0.96, .572, bz - .008), (0, -1, 0), .0030, silver)

    # Bolted black steel horizontal gunsight mounting crossbar spanning the green brow arch
    crossbar_pts = [(-.225, .568, .556), (-.150, .566, .578), (-.055, .564, .584),
                    (.055, .564, .584), (.150, .566, .578), (.225, .568, .556)]
    for a, b in zip(crossbar_pts, crossbar_pts[1:]):
        strip("Sight mounting crossbar", (a, b), .018, .014, black)
    for bx, bz in ((-.195, .564), (-.110, .580), (.110, .580), (.195, .564)):
        disk("Crossbar hex bolt", bx, .558, bz, .0055, .007, alloy, 6)
    # Curved black rubber windscreen hot-air/demister hose along starboard brow (FOF photo)
    smooth_pipe("Windscreen demister hose", [
        (.048, .560, .608), (.115, .556, .596), (.188, .554, .568),
        (.246, .552, .534), (.282, .548, .512),
    ], .0105, rubber, resolution=3)
    rod("Demister hose clamp", (.242, .552, .536), (.256, .551, .528), .0125, alloy, 16)

    # Iconic Spitfire arched-crest shock-mounted blind-flying six-pack sub-panel (#6)
    # Standard RAF 12.25 x 8.5 in (312 x 216 mm) trapezoidal plate calibrated from FOF (2.048 px/mm).
    bf_outline = [
        (-.148, .260), (.148, .260), (.156, .456), (.115, .467), (.056, .474),
        (0.0, .476), (-.056, .474), (-.115, .467), (-.156, .456),
    ]
    # Dark recessed mounting sub-lip behind the blind-flying plate for crisp shadow depth
    plate("Blind flying shadow lip", [(x * 0.97, z) for x, z in bf_outline], .574, .012, rubber)
    plate("Blind flying panel", bf_outline, .560, .022, blind)

    # Padded black leather glare-shield coaming tucked behind the green brow arch
    coaming_pts = [(x * 0.99, .586, z + .009) for x, z in arch[2:] + arch[:1]]
    pipe("Padded leather crash pad", coaming_pts, .014, pad, 2)
    # Forward glare-shield hood extension under the windscreen base (extends to y=0.752 to seal lower sill corners)
    glare_rear = [(x * 0.98, .584, z + .010) for x, z in arch[3:12]]
    glare_front = [(x * 0.88, .748, min(z + .046, .664)) for x, z in arch[3:12]]
    n_g = len(glare_rear)
    skin_thickness(mesh("Glare shield deck", [*glare_rear, *glare_front],
                        [(i, i + 1, n_g + i + 1, n_g + i) for i in range(n_g - 1)],
                        panel, True), .006)

    # Five shock-mounting rubber bushes & bright retaining screws on the blind-flying plate
    for x, z in ((-.136, .274), (.136, .274), (-.142, .446), (.142, .446), (0.0, .464)):
        disk("Isolation mount", x, .556, z, .0085, .009, rubber, 16)
        screw(x, .551, z, .0042)

    # AP 1565B/J instrument layout calibrated to FOF straight-on panel (2.048 px/mm, RAF 311 x 216 mm 6-pack)
    bakelite_brown_gauges = {"Boost", "OilTemp", "Coolant"}
    gauges = (
        ("Airspeed", -.101, .408, .042), ("Horizon", 0.0, .408, .043), ("Climb", .101, .408, .042),
        ("Altitude", -.101, .321, .041), ("Direction", 0.0, .321, .037), ("Turn", .101, .321, .041),
        ("Rpm", .220, .447, .040), ("Boost", .272, .377, .027),
        ("Coolant", .293, .309, .025), ("OilTemp", .232, .309, .025),
        ("Fuel", .188, .258, .024), ("Brakes", -.230, .267, .025),
        ("Oxygen", -.192, .452, .022), ("ElevTrimGauge", -.180, .303, .022),
    )
    glazing = []
    for name, x, z, r in gauges:
        y = .553 if abs(x) < .160 else .576
        is_small_bakelite = name in bakelite_brown_gauges
        bmat = bakelite_brown if is_small_bakelite else black
        rim(f"{name} bezel", x, y, z, r, bezel_mat=bmat, slim=is_small_bakelite)
        dial_y = y - (.0022 if is_small_bakelite else .0035)
        glass_y = y - (.0068 if is_small_bakelite else .010)
        needle_y = y - (.0042 if is_small_bakelite else .0065)
        boss_y = y - (.0058 if is_small_bakelite else .0085)
        dial_r = (.93 if is_small_bakelite else .91) * r
        glass_r = (.910 if is_small_bakelite else .870) * r
        face(f"{name} dial", x, dial_y, z, dial_r, SLOTS[name])
        circle = circular(glass_r, glass_y, 40)
        glazing.append(mesh("Gauge cover", [(x + vx, yy, z + vz) for vx, yy, vz in circle],
                            [tuple(range(len(circle)))], gauge_glass))
        # Authentic 4-corner instrument mounting screws (not 2!)
        for dx in (-.78, .78):
            for dz in (-.78, .78):
                screw(x + dx * r, y - .004, z + dz * r, .0024)
        if name == "Horizon":
            live.append(face("HorizonBall", x, needle_y, z, .70 * r))
        elif name == "Direction":
            live.append(face("DirectionCard", x, needle_y, z, .72 * r, SLOTS["Compass"]))
            block("Lubber line", (x, y - .009, z + r * .54), (.002, .002, .013), ink, .0005)
        elif name == "ElevTrimGauge":
            # AP 1565J #24 live horizontal pointer pivoted on left hub, swinging +/-50 deg
            hub_x = x - .42 * r
            ptr_len = 1.18 * r
            ptr_w = .0018
            ptr_outline = [
                (-.003, -ptr_w), (.72 * ptr_len, -ptr_w * 0.85), (ptr_len, 0.0),
                (.72 * ptr_len, ptr_w * 0.85), (-.003, ptr_w),
            ]
            ptr_obj = mesh("NeedleElevTrim", [(a, 0, b) for a, b in ptr_outline],
                           [tuple(range(len(ptr_outline)))], ink)
            ptr_obj.location = (hub_x, needle_y, z)
            live.append(ptr_obj)
            disk("Elev trim needle boss", hub_x, boss_y, z, .0036, .0028, ink, 12)
        elif name not in {"Oxygen"}:
            obj = needle("Needle" + name, x, needle_y, z, .86 * r)
            disk("Needle boss", x, boss_y, z, .0045, .003, ink, 12)
            if name == "Brakes":
                obj.rotation_euler.y = math.radians(-135)
                live.remove(obj)
                for j, offset in enumerate((-.007, .007)):
                    parked = needle(f"BrakeParked{j}", x + offset, y - .0075, z - .004, .40 * r, .0011)
                    parked.rotation_euler.y = math.radians(-95 - 22 * j)
                    live.remove(parked)
            if name == "Altitude":
                needle("NeedleAltitudeThousands", x, y - .0095, z, .57 * r, .003)
            if name == "Turn":
                ball = disk("SlipBall", x, y - .0075, z - .36 * r, .0038, .004, buff, 14)
                live.append(ball)

    # Helper to mount a crisp textured face quad onto a rectangular instrument housing
    def rect_face(name, x, y, z, width, height, key):
        hw, hh = width * 0.5, height * 0.5
        return atlas_card(name, key, [(x - hw, y, z - hh), (x + hw, y, z - hh),
                                      (x + hw, y, z + hh), (x - hw, y, z + hh)])

    # AP 1565J #20: Iconic vertical edgewise Oil Pressure strip gauge right next to six-pack (FOF x=+0.181, z=0.309)
    block("Oil pressure strip housing", (.181, .576, .309), (.024, .016, .054), alloy, .002)
    block("Oil pressure strip frame", (.181, .572, .309), (.020, .010, .048), black, .0015)
    rect_face("Oil pressure strip face", .181, .566, .309, .018, .045, "OilPressure")
    glazing.append(mesh("Gauge cover", [(.172, .564, .286), (.190, .564, .286),
                                        (.190, .564, .332), (.172, .564, .332)], [(0, 1, 2, 3)], gauge_glass))

    # AP 1565J #2: Iconic vertical Undercarriage Indicator box (UP red / DOWN green / CHASSIS, FOF x=-0.188, z=0.360)
    block("Undercarriage indicator housing", (-.188, .574, .360), (.040, .020, .058), black, .0025)
    rect_face("Undercarriage indicator face", -.188, .563, .360, .034, .052, "ChassisIndicator")
    # Separate live illuminated UP (red) and DOWN (green) semi-transparent windows per AP 1565J §14(a)
    for lamp_name, (u0, u1, v0, v1) in CHASSIS_LAMP_WINDOWS.items():
        x0 = -.188 + (u0 - 0.5) * .034
        x1 = -.188 + (u1 - 0.5) * .034
        z0 = .360 + (v0 - 0.5) * .052
        z1 = .360 + (v1 - 0.5) * .052
        lamp_obj = atlas_card(lamp_name, "ChassisIndicator", [(x0, .5618, z0), (x1, .5618, z0),
                                                              (x1, .5618, z1), (x0, .5618, z1)],
                              ((u0, v0), (u1, v0), (u1, v1), (u0, v1)))
        live.append(lamp_obj)
    # Raised sliding night-shutter bar across middle + 6-lobed dimmer/shutter knob above
    block("Undercarriage shutter bar", (-.188, .560, .362), (.034, .005, .005), steel, .001)
    disk("Undercarriage dimmer base", -.188, .572, .400, .011, .012, black, 16)
    for k in range(6):
        a = k * math.tau / 6
        disk("Undercarriage dimmer lobe", -.188 + .010 * math.cos(a), .564, .400 + .010 * math.sin(a), .0042, .009, black, 10)
    disk("Undercarriage dimmer nut", -.188, .559, .400, .0038, .004, alloy, 10)

    # AP 1565J #5: Iconic brushed-alloy Flap Selector Gate & live "UP/DOWN" finger paddle lever (FOF x=-0.182, z=0.510)
    block("Flap selector plate", (-.182, .578, .510), (.034, .010, .038), alloy, .002)
    block("Flap selector slot", (-.182, .572, .510), (.010, .006, .026), black, .001)
    disk("Flap lever boss", -.182, .566, .504, .0075, .012, alloy, 14)
    flap_pivot = (-.182, .566, .504)
    flap_parts = [
        rod("Flap lever", (-.182, .562, .504), (-.182, .550, .528), .0042, alloy, 14),
        block("Flap paddle", (-.182, .548, .532), (.018, .006, .016), alloy, .002),
    ]
    animated_specs.append(("FlapLever", flap_parts, flap_pivot, None))
    for dx in (-.013, .013):
        for dz in (-.015, .015):
            screw(-.182 + dx, .572, .510 + dz, .0020)

    # AP 1565J #4 (Nav lamps), #8 (Sight dimmer switch), & Oxygen emergency lever (#3)
    for x, z in ((-.236, .498), (-.236, .448), (-.258, .392)):
        block("Switch plate", (x, .577, z), (.022, .012, .028), black, .002)
        disk("Panel collar", x, .567, z, .0060, .006, alloy, 12)
        rod("Toggle", (x, .565, z), (x, .553, z + .009), .0024, red if x < -.25 else silver, 10)

    # AP 1565B Spitfire Mk IIa (single-stage Merlin XII): brushed-alloy identity & armament plate
    # (no Mk IX 2-stage supercharger test button or intercooler warning lamp)
    placard("Cooling", .208, .576, .377, .044, .032)
    for dx in (-.018, .018):
        for dz in (-.012, .012):
            rivet("Data plate rivet", (.208 + dx, .574, .377 + dz), (0, -1, 0), .0018, alloy)

    # AP 1565J #18/#19: Fuel Contents push-to-test button & Fuel Pressure Warning lamp (starboard of Fuel dial)
    disk("Fuel test button housing", .244, .574, .258, .0075, .012, steel, 14)
    disk("Fuel test button", .244, .565, .258, .0052, .008, black, 12)
    disk("Lamp socket", .286, .574, .258, .0080, .012, black, 14)
    disk("Lamp lens", .286, .566, .258, .0050, .006, red, 12)

    # AP 1565J #1: Dual Magneto Ignition Switches with protective guards (far lower-left, FOF x=-0.286, z=0.284)
    block("Magneto switch plate", (-.286, .576, .284), (.034, .010, .040), black, .002)
    for x in (-.294, -.278):
        pipe("Magneto guard", [(x - .0055, .574, .274), (x - .0055, .556, .274),
                               (x + .0055, .556, .292), (x + .0055, .574, .292)], .0016, steel, 1)
        disk("Magneto switch", x, .569, .283, .0044, .008, alloy, 12)
        rod("Magneto toggle", (x, .566, .283), (x, .554, .290), .0018, silver, 10)

    # AP 1565J #23 (Floodlight dimmers) & #21/#22 (Starter / Booster-coil with hinged covers)
    for x in (-.112, -.056):
        disk("Dimmer housing", x, .575, .224, .0105, .014, black, 16)
        disk("Dimmer knob", x, .563, .224, .0082, .012, black, 16)
        block("Dimmer pointer", (x, .556, .227), (.0024, .003, .010), alloy, .0005)
    # AP 1565B Spitfire Mk IIa Coffman 5-cartridge ("shotgun") starter controls:
    # Left (x=0.060): cartridge breech indexing T-pull toggle; Right (x=0.112): guarded firing button
    block("Coffman index base", (.060, .575, .224), (.026, .014, .028), black, .002)
    disk("Coffman index collar", .060, .566, .224, .0090, .010, brass, 16)
    rod("Coffman index shaft", (.060, .564, .224), (.060, .544, .224), .0038, steel, 12)
    rod("Coffman index T-grip", (.044, .542, .224), (.076, .542, .224), .0055, black, 14)
    block("Starter cover base", (.112, .575, .224), (.026, .014, .028), black, .002)
    disk("Coffman starter housing", .112, .566, .224, .0095, .010, brass, 16)
    disk("Coffman starter button", .112, .559, .224, .0065, .008, red, 14)
    block("Starter safety flap", (.112, .560, .238), (.022, .016, .004), alloy, .001, (math.radians(-28), 0, 0))

    # Crisp Air Ministry data placards around the panel (FOF placement)
    for key, x, z, width, height in (
        ("Flaps", -.128, .506, .052, .016), ("Ignition", -.286, .316, .042, .015),
        ("FuelLamp", .270, .226, .048, .016), ("Starting", .086, .201, .092, .014),
    ):
        placard(key, x, .578, z, width, height)

    # Dual hooded cockpit instrument floodlight lamps tucked cleanly under upper green arch
    for s in (-1, 1):
        lx, ly, lz = s * .198, .568, .556
        block("Floodlight mount", (lx, .578, lz), (.020, .016, .020), rail, .003)
        rod("Floodlight stem", (lx, .575, lz), (lx - s * .006, .548, lz - .004), .0045, steel, 12)
        rod("Floodlight hood", (lx - s * .005, .554, lz + .002),
            (lx - s * .018, .534, lz - .014), .011, black, 16)
        disk("Floodlight dimmer cap", lx - s * .004, .558, lz + .005, .0075, .006, brass, 12)

    # Riveted RAF Interior Grey-Green lower structural bulkhead arch below instrument panel
    lower_arch_outer = [(-.356, .010), (-.354, .198), (.354, .198), (.356, .010)]
    lower_arch_cut = [(.185, .010), (.172, .076), (.135, .132), (.072, .168),
                      (0.0, .178), (-.072, .168), (-.135, .132), (-.172, .076), (-.185, .010)]
    plate("Lower green structural arch", lower_arch_outer + lower_arch_cut, .578, .020, paint)
    for rx, rz in lower_arch_cut[1:-1]:
        rivet("Lower arch rivet", (rx * 1.12, .576, rz + .008), (0, -1, 0), .0028, silver)

    # Main Fuel Cock ("ON / OFF") plate & lever + Brass Ki-Gass priming pump on lower green arch
    block("Fuel cock plate", (.086, .568, .136), (.030, .016, .062), alloy, .002)
    placard("FuelCock", .086, .558, .136, .024, .054)
    rod("Fuel cock lever", (.086, .560, .130), (.086, .538, .148), .004, steel, 12)
    build_smooth_knob("Fuel cock knob", .086, .534, .151, .008, .008, .008, bakelite_brown)
    # Brass knurled Ki-Gass priming pump (FOF starboard photo)
    disk("Ki-Gass flange", .172, .574, .160, .019, .008, brass, 18)
    rod("Ki-Gass plunger stem", (.172, .574, .160), (.172, .544, .160), .0065, brass, 14)
    disk("Ki-Gass knurled handle", .172, .540, .160, .013, .014, brass, 18)

    # P8 Compass below the panel + brass deviation card holder
    x, y, z = 0, .493, .176
    block("Compass bracket", (0, .548, .166), (.118, .096, .038), rail)
    rim("Compass case", x, y, z, .048)
    live.append(face("CompassCard", x, y - .0065, z, .042, SLOTS["Compass"]))
    block("Compass lubber", (0, y - .012, z + .030), (.002, .002, .013), ink, .0005)
    # Brass deviation card frame right beside compass bracket
    block("Deviation card frame", (-.126, .569, .154), (.052, .008, .036), brass, .002)
    block("Deviation card face", (-.126, .564, .154), (.042, .003, .026), webbing, .0008)

    # -----------------------------------------------------------------------
    # Transverse channel frames, riveted lap skin and longerons (fitted to MH434)
    # Fully sealed floor and forward/aft bulkheads (zero sky/light leaks!)
    # -----------------------------------------------------------------------
    block("Lower fuselage skin", (0, -.013, -.106), (.690, 1.380, .028), paint, .010)
    # Contoured full-width forward footwell bulkhead at Y=0.618..0.638 (42 mm clear ahead of starboard gauges
    # at Y=0.576 and >=8 mm ahead of full-forward rudder pedal stroke, contoured inside exterior fuselage skin!)
    def _bh_x(z: float, fallback: float) -> float:
        hit, _, _, _ = fuselage_bvh.ray_cast(Vector((0.0, .630, z)), Vector((1.0, 0.0, 0.0)), 1.0)
        if hit is not None:
            return min(fallback, max(0.06, hit.x - .018))
        return fallback

    fwd_bh = [
        (-_bh_x(-.110, .335), -.125), (_bh_x(-.110, .335), -.125),
        (_bh_x(.195, .348), .195), (_bh_x(.348, .338), .348),
        (_bh_x(.458, .300), .458), (_bh_x(.534, .248), .534),
        (0.0, .605),
        (-_bh_x(.534, .248), .534), (-_bh_x(.458, .300), .458),
        (-_bh_x(.348, .338), .348), (-_bh_x(.195, .348), .195),
    ]
    plate("Forward footwell bulkhead", fwd_bh, .618, .020, paint)
    # Closed aft seat bulkhead so zero backlight leaks from behind the seat
    aft_bh = [
        (-.350, -.125), (.350, -.125), (.346, .200), (.336, .380),
        (.326, .494), (-.326, .494), (-.336, .380), (-.346, .200),
    ]
    plate("Aft cockpit bulkhead", aft_bh, -.685, .020, paint)
    for s in (-1, 1):
        ny, nz = 39, 23
        verts = [(s * wall_x(yy, zz), yy, zz)
                 for yy in (-.69 + i * 1.35 / (ny - 1) for i in range(ny))
                 for zz in (-.13 + i * .626 / (nz - 1) for i in range(nz))]
        faces = [(i * nz + j, i * nz + j + 1, (i + 1) * nz + j + 1, (i + 1) * nz + j)
                 for i in range(ny - 1) for j in range(nz - 1)]
        skin_thickness(mesh("Rolled side skin", verts, faces if s > 0 else [f[::-1] for f in faces],
                            paint, True), .004)
        block("Footboard", (s * .173, .222, -.080), (.193, .827, .025), rail)
        for i in range(8):
            block("Anti-slip tread", (s * .173, .392 + i * .022, -.065), (.166, .009, .004), rubber, .001)
        for yy in (-.56, -.32, -.08, .155, .39, .595):
            def section(zz):
                wx = wall_x(yy, zz)
                return [(s * (wx - depth), yy + offset, zz) for depth, offset in
                        ((.001, -.014), (.006, -.014), (.007, -.006), (.018, -.005),
                         (.021, -.003), (.021, .005), (.017, .009), (.002, .010))]
            chain = [p for i in range(22) for p in section(-.11 + i * .027)]
            mesh("Pressed frame channel", chain,
                 [tuple(reversed(f)) if s < 0 else f for i in range(21) for j in range(7)
                  for f in [(i * 8 + j, (i + 1) * 8 + j, (i + 1) * 8 + j + 1, i * 8 + j + 1)]], rail, True)
            for i in range(17):
                zz = -.07 + i * .030
                rivet("Frame flange rivet", (s * (wall_x(yy, zz) - .007), yy - .010, zz), (-s, 0, 0), .0025,
                      silver if i % 4 == 1 else paint)
        for zz in (.055, .164, .275, .388, .448):
            ys_l = [-.59 + i * .0375 for i in range(33)]
            for a, b in zip(ys_l[::4], ys_l[4::4]):
                strip("Lapped longitudinal stiffener",
                      [(s * (wall_x(yy, zz) - .006), yy, zz) for yy in (a, b)], .009, .012, rail)
            for i, yy in enumerate(ys_l):
                rivet("Skin lap rivet", (s * (wall_x(yy, zz) - .0015), yy, zz - .014), (-s, 0, 0), .0022,
                      silver if i % 9 == 0 else paint)

        # Sleek cockpit sill tucked cleanly along MH434 canopy rail
        sill_ys = (-.52, -.24, .00, .28, .54)
        pipe("Cockpit sill", [(s * wall_x(yy, .494), yy, .494) for yy in sill_ys], .010, rail)
        for i in range(15):
            yy = -.20 + i * .046
            rod("Sill rivet", (s * wall_x(yy, .494), yy, .499),
                (s * wall_x(yy, .494), yy, .505), .0028, silver, 8)
        for i in range(4):
            zz = .111 + i * .011
            pipe("Clipped loom", [
                (s * (wall_x(-.53, zz) - .022), -.53, zz),
                (s * (wall_x(.19, zz) - .022), .19, zz),
                (s * (wall_x(.43, zz + .038) - .022), .43, zz + .038),
                (s * (wall_x(.59, zz + .11) - .022), .59, zz + .11),
            ], .0035, rubber if i % 2 else brass)
        for yy in (-.54, -.27, .015, .25, .415, .55):
            block("Loom saddle", (s * (wall_x(yy, .132) - .022), yy, .142), (.011, .017, .065), steel)
            for zz in (.110, .168):
                rivet("Clip screw", (s * (wall_x(yy, zz) - .028), yy, zz), (-s, 0, 0), .003, silver)
        for i in range(15):
            yy = -.07 + i * .036
            rivet("Footboard fastener", (s * .249, yy, -.066), (0, 0, 1), .0032, silver)
        # Parallel-link rudder pedals (neutral y = 0.525 gives +/-85 mm fore/aft stroke
        # with >=17 mm clearance to the forward footwell bulkhead at y = 0.634).
        py_n = .525
        pedal_parts = [
            rod("Rudder linkage", (s * .178, .25, -.052), (s * .178, py_n + .012, -.024), .013, steel, 20),
            # Authentic brushed light-alloy ribbed Spitfire rudder footplates (FOF starboard photo)
            smooth_block("Pedal tread", (s * .178, py_n, -.010), (.145, .024, .058), alloy, .006, segments=4),
        ]
        for i in range(5):
            pedal_parts.append(block("Pedal grip ridge", (s * .178, py_n - .014, -.030 + i * .010),
                                     (.132, .005, .0045), alloy, .001))
        stirrup_pts = [
            (s * .238, py_n - .019, -.030), (s * .236, py_n - .021, .016), (s * .232, py_n - .023, .052),
            (s * .224, py_n - .025, .066), (s * .206, py_n - .027, .074), (s * .178, py_n - .027, .075),
            (s * .150, py_n - .027, .074), (s * .132, py_n - .025, .066), (s * .124, py_n - .023, .052),
            (s * .121, py_n - .021, .016), (s * .119, py_n - .019, -.030),
        ]
        pedal_parts.append(smooth_pipe("Pedal stirrup", stirrup_pts, .0085, alloy, resolution=4))
        for i in range(5):
            pedal_parts.append(disk("Pedal fastener", s * .178 + (i - 2) * .025, py_n - .016, -.026,
                                    .0028, .005, steel, 10))
        pedal_parts.append(block("Rudder crossbar bracket", (s * .178, py_n + .018, -.031),
                                 (.068, .068, .038), alloy, .003))
        animated_specs.append((
            "RudderPedalRight" if s > 0 else "RudderPedalLeft",
            pedal_parts,
            (s * .178, py_n, -.010),
            None,
        ))
        placard_floor("FootRest", s * .173, .315, -.066, .090, .034)
    block("Rudder crossbar mount", (0, .580, -.074), (.160, .048, .092), rail, .005)
    rod("Rudder pedal crossbar", (-.254, .580, -.034), (.254, .580, -.034), .018, steel, 28)

    # -----------------------------------------------------------------------
    # Fuselage closures that replace the hidden exterior FuselageCenter decks.
    # AircraftVisual hides FuselageCenter in cockpit view and the exterior
    # airframe skin is back-face culled. The razorback crown (z ~0.91) is above
    # the pilot eye, so without these the eye looks into the open FuselageRear
    # cut (the whole rear fuselage vanishes when looking aft) and, through the
    # bottom of the windscreen, into the open FuselageFront cut. Sections are
    # ray-cast on the exterior skin and inset so nothing pokes through it. The
    # decking is solid metal, as on the aircraft: the exterior aft quarter
    # glazing is an overlay on solid skin, not an opening.
    # -----------------------------------------------------------------------
    deck_inset = .0038

    def deck_ring(y, z_low, centre_z, inset=deck_inset, sample_y=None, half_count=16):
        """Starboard sill -> crown -> port sill section, `inset` inside the skin at y."""
        sy = y if sample_y is None else sample_y
        origin = Vector((0.0, sy, centre_z))

        def cast(theta):
            d = Vector((math.cos(theta), 0.0, math.sin(theta)))
            hit, normal, _, _ = fuselage_bvh.ray_cast(origin, d, 1.5)
            if hit is None:
                raise RuntimeError(f"exterior fuselage open at y={sy:.3f}, theta={math.degrees(theta):.1f}")
            n = Vector(normal)
            if n.dot(d) < 0.0:
                n.negate()
            p = hit - n * inset
            return Vector((max(0.0, p.x), y, p.z))

        lo, hi = math.radians(-80.0), math.radians(88.0)
        for _ in range(36):
            mid = .5 * (lo + hi)
            if cast(mid).z > z_low:
                hi = mid
            else:
                lo = mid
        half = [cast(hi + (math.pi / 2 - hi) * i / half_count) for i in range(half_count + 1)]
        half[-1].x = 0.0
        return [tuple(p) for p in half] + [(-p.x, y, p.z) for p in reversed(half[:-1])]

    def section_loft(name, rings, mat, closed):
        n, m = len(rings[0]), len(rings)
        span = n if closed else n - 1
        faces = [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
                 for i in range(m - 1) for j in range(span)]
        if closed:
            faces += [tuple(range(n)), tuple(range(m * n - 1, (m - 1) * n - 1, -1))]
        return mesh(name, [p for ring in rings for p in ring], faces, mat, smooth=True)

    # Forward: closed fairing from the windscreen foot (exterior deck opens at
    # y ~0.73) into FuselageFront (cut at y = 0.90). Its aft face is what the
    # bottom few centimetres of the windscreen look onto, as on the real foot.
    # The eye sits only ~1 cm above this crown, so the inset tapers to 0.3 mm
    # at the cut: a full inset leaves a grazing slit into the open FuselageFront.
    fwd_ys = [.742 + (.902 - .742) * i / 8 for i in range(9)]
    section_loft("Windscreen deck fairing",
                 [deck_ring(y, .470, .550, inset=max(.0003, deck_inset * min(1.0, (.902 - y) / .100)))
                  for y in fwd_ys], rail, closed=True)

    # Aft: turtle-deck inner skin from the hood's rear bow (exterior deck starts
    # at y ~-0.267) into FuselageRear (cut at y = -0.80). Behind the seat
    # bulkhead no sidewall covers below the sill, so the skin drops lower there.
    def deck_z_low(y):
        t = max(0.0, min(1.0, (-.665 - y) / .035))
        return .470 + (.330 - .470) * t

    aft_ys = [-.262 + (-.805 + .262) * i / 22 for i in range(23)]
    aft_rings = [deck_ring(y, deck_z_low(y), .600, sample_y=min(y, -.550)) for y in aft_ys]
    skin_thickness(section_loft("Rear decking skin", aft_rings, paint, closed=False), .0035)
    # Forward shoulder cheeks of the aft decking bridging y = -0.266 -> -0.156 strictly below
    # the slanted rear edge of HoodPane/Hood slim alloy bow (z <= 0.600) down to Rolled side skin
    # (z = 0.470), closing the rear-sill shoulder behind the pilot without obstructing rear glass.
    for side in (-1, 1):
        cheek_ys = [-.266 + (-.156 - (-.266)) * i / 8 for i in range(9)]
        cheek_rows = []
        for cy in cheek_ys:
            ring_c = deck_ring(cy, .470, .600, inset=.0055, sample_y=-.550)
            # Take starboard (first half) or port (second half) points up to the shoulder line z <= 0.608
            half_pts = ring_c[:len(ring_c) // 2 + 1] if side > 0 else list(reversed(ring_c[len(ring_c) // 2:]))
            t_f = (cy - (-.266)) / (-.156 - (-.266))
            z_cap = .690 * (1.0 - t_f) + .598 * t_f
            # Resample 9 points uniformly in z from 0.470 to z_cap along the fuselage shoulder
            row_c = []
            for j in range(9):
                zt = .470 + (z_cap - .470) * j / 8.0
                # Interpolate x(z) on half_pts
                px_val = half_pts[0][0]
                for a, b in zip(half_pts, half_pts[1:]):
                    if (a[2] <= zt <= b[2]) or (b[2] <= zt <= a[2]):
                        dz = b[2] - a[2]
                        u = (zt - a[2]) / dz if abs(dz) > 1e-6 else 0.0
                        px_val = a[0] + (b[0] - a[0]) * u
                        break
                else:
                    if zt > half_pts[-1][2]:
                        px_val = half_pts[-1][0]
                row_c.append((px_val, cy, zt))
            cheek_rows.append(row_c)
        n_c = len(cheek_rows[0])
        m_c = len(cheek_rows)
        c_faces = [
            (i * n_c + j, i * n_c + j + 1, (i + 1) * n_c + j + 1, (i + 1) * n_c + j)
            for i in range(m_c - 1) for j in range(n_c - 1)
        ]
        skin_thickness(
            mesh("Rear decking shoulder fairing", [p for r in cheek_rows for p in r],
                 c_faces if side > 0 else [f[::-1] for f in c_faces], paint, smooth=True),
            .004,
        )
        # Close the small forward step at y = -0.156.. -0.168 inward to Seat armour width so no grazing
        # ray slips between the shoulder fairing and the cockpit side sill.
        step_outer = cheek_rows[-1]
        step_inner = [(side * max(.145, abs(p[0]) - .095), p[1] - .014, p[2]) for p in step_outer]
        s_faces = [
            (j, j + 1, n_c + j + 1, n_c + j) for j in range(n_c - 1)
        ]
        skin_thickness(
            mesh("Rear decking shoulder lip", [*step_outer, *step_inner],
                 s_faces if side > 0 else [f[::-1] for f in s_faces], paint, smooth=True),
            .004,
        )
    deck_centre = .600
    decking_frame_prof = [(-.009, 0.0), (.009, 0.0), (.009, .003), (.0025, .003),
                          (.0025, .016), (-.0025, .016), (-.0025, .003), (-.009, .003)]
    for fy in (-.560, -.680):
        pts = deck_ring(fy, deck_z_low(fy), deck_centre, inset=.0058)
        swept_section("Decking frame", pts, decking_frame_prof,
                      lambda p, fy=fy: Vector((0.0, fy, deck_centre)) - Vector(p), rail, split_deg=30.0)
        for k in range(2, len(pts) - 2, 4):
            p = Vector(pts[k])
            n_in = (Vector((0.0, fy, deck_centre)) - p).normalized()
            for side in (-1, 1):
                rivet("Frame flange rivet", tuple(p + n_in * .0031 + Vector((0.0, side * .0062, 0.0))),
                      tuple(n_in), .0022, silver if k % 8 == 2 else paint)
    swept_section("Decking crown stringer",
                  [(0.0, ring[len(ring) // 2][1], ring[len(ring) // 2][2] - .0020) for ring in aft_rings],
                  [(-.006, 0.0), (.006, 0.0), (.006, .010), (-.006, .010)],
                  lambda _p: Vector((0.0, 0.0, -1.0)), rail, split_deg=30.0)
    # Closing bulkhead at the FuselageRear cut: no head position sees past it.
    close_ring = deck_ring(-.800, .330, deck_centre, inset=.0050)
    plate("Decking closing bulkhead", [(x, z) for x, _, z in close_ring], -.800, .012, paint)
    stiff_hit, _, _, _ = fuselage_bvh.ray_cast(Vector((0.0, -.800, .640)), Vector((1.0, 0.0, 0.0)), 1.0)
    stiff_x = (stiff_hit.x if stiff_hit is not None else .26) - .018
    strip("Bulkhead stiffener", ((-stiff_x, -.784, .640), (stiff_x, -.784, .640)), .008, .022, rail)
    for k in range(1, len(close_ring) - 1, 3):
        x, _, z = close_ring[k]
        radial = Vector((x, 0.0, z - deck_centre)).normalized()
        rivet("Bulkhead rivet", (x - radial.x * .012, -.788, z - radial.z * .012), (0, 1, 0), .0024, silver)

    # -----------------------------------------------------------------------
    # Port throttle/propeller quadrant, deeply scalloped Bakelite trim wheels,
    # lightening-hole structural rail, map case, & port access door + crowbar
    # -----------------------------------------------------------------------
    qw = wall_x(.289, .288)
    lever_names = ("ThrottleLever", "PropLever", "MixtureLever")
    for idx, dx in enumerate((.026, .050, .072)):
        qx = -(qw - dx)
        qy, qz = .289, .288
        outline = [(qy + .094 * math.cos(a), qz + .082 * math.sin(a))
                   for a in (math.pi * i / 36 for i in range(37))] + [(qy - .094, qz - .026), (qy + .094, qz - .026)]
        obj = mesh("Throttle quadrant cheek", [(qx, yy, zz) for yy, zz in outline],
                   [tuple(range(len(outline)))], black if idx == 1 else rail)
        mod = obj.modifiers.new("Plate thickness", "SOLIDIFY")
        mod.thickness = .0042
        # Build each lever vertical in its neutral midpoint pose about the quadrant spindle
        # (qx, qy, qz) so +/-half_arc sweeps symmetrically forward (OPEN/INC) and aft (SHUT/DEC).
        z_tip = .406 - idx * .014
        lever_parts = [
            rod("Engine control lever", (qx, qy, qz), (qx, qy, z_tip - .010), .0055, steel, 18),
            rod("Engine control collar", (qx, qy, z_tip - .013), (qx, qy, z_tip - .007), .0075, alloy, 16),
        ]
        # Authentic RAF contoured grips (no oversized candy jelly-beans!)
        if idx == 0:
            # Horizontal oval black Bakelite throttle grip
            lever_parts.append(build_smooth_knob("Engine control grip", qx + .008, qy, z_tip, .019, .016, .011, black))
        elif idx == 1:
            # Compact turned dark-Bakelite / alloy propeller speed knob
            lever_parts.append(build_smooth_knob("Engine control grip", qx + .002, qy, z_tip, .011, .014, .011, black))
        else:
            # Slender dark reddish-brown Bakelite mixture/cut-out knob
            lever_parts.append(build_smooth_knob("Engine control grip", qx, qy, z_tip, .0095, .015, .0095, bakelite_brown))
        animated_specs.append((lever_names[idx], lever_parts, (qx, qy, qz), None))
    placard_side("ThrottleStencil", -(qw - .076), .292, .332, .090, .025, normal_x=1.0)
    placard_side("PropPitch", -(qw - .076), .292, .300, .090, .023, normal_x=1.0)
    block("Throttle quadrant mount", (-(qw - .014), .289, .275), (.032, .185, .042), rail, .004)
    rod("Quadrant friction spindle", (-(qw - .016), .286, .275), (-(qw - .096), .286, .275), .0075, steel, 20)
    smooth_shade(bevel(rod("Knurled quadrant friction knob", (-(qw - .084), .286, .275), (-(qw - .104), .286, .275),
                           .019, black, 32), .0022, 2))
    for i in range(18):
        a = i * math.tau / 18
        yy, zz = .286 + .018 * math.cos(a), .275 + .018 * math.sin(a)
        rod("Friction knob knurl", (-(qw - .085), yy, zz), (-(qw - .103), yy, zz), .0022, black, 6)

    # Iconic deeply scalloped solid Bakelite Elevator Trim Wheel (#30) & Rudder Bias Knob (#27, FOF port photo)
    for w_name, ty, tz, r, thick, n_flutes in (
        ("ElevatorTrimWheel", .083, .251, .064, .022, 16),
        ("RudderTrimWheel", -.071, .212, .033, .018, 10),
    ):
        tw = wall_x(ty, tz)
        tx = -(tw - .040)
        rod("Trim axle", (-(tw - .002), ty, tz), (tx + .014, ty, tz), .015, rail, 18)
        # Solid deeply scalloped Bakelite wheel disc (authentic FOF port sidewall silhouette)
        n_ring = n_flutes * 4
        disc_rings = []
        for dx_w, r_scale in ((-thick * 0.5, 0.94), (-thick * 0.35, 1.0), (thick * 0.35, 1.0), (thick * 0.5, 0.94)):
            ring_t = []
            for j in range(n_ring):
                a = math.tau * j / n_ring
                scallop = 1.0 + 0.085 * math.cos(a * n_flutes)
                rr = r * r_scale * scallop
                ring_t.append((tx + dx_w, ty + rr * math.cos(a), tz + rr * math.sin(a)))
            disc_rings.append(ring_t)
        d_verts = [p for rg in disc_rings for p in rg]
        d_faces = [
            (i * n_ring + j, i * n_ring + (j + 1) % n_ring,
             (i + 1) * n_ring + (j + 1) % n_ring, (i + 1) * n_ring + j)
            for i in range(len(disc_rings) - 1) for j in range(n_ring)
        ]
        d_faces.append(tuple(range(n_ring - 1, -1, -1)))
        d_faces.append(tuple((len(disc_rings) - 1) * n_ring + j for j in range(n_ring)))
        wheel_parts = [
            mesh("Trim wheel", d_verts, d_faces, black, smooth=True),
            rod("Trim hub nut", (tx + thick * 0.45, ty, tz), (tx + thick * 0.65, ty, tz), .008, alloy, 6),
        ]
        if w_name == "ElevatorTrimWheel":
            # Authentic off-centre finger index boss (FOF port photo) so rotation reads clearly
            wheel_parts.append(rod("Trim wheel index boss", (tx + thick * 0.44, ty + .032, tz + .014),
                                   (tx + thick * 0.56, ty + .032, tz + .014), .007, steel, 14))
        else:
            # White/alloy radial index mark on rudder bias handwheel (FOF port photo)
            wheel_parts.append(block("Rudder trim index bar", (tx + thick * 0.52, ty, tz + .015),
                                     (.003, .0035, .016), ink, .0006))
        animated_specs.append((w_name, wheel_parts, (tx, ty, tz), None))
    placard_side("ElevTrim", -(wall_x(.083, .342) - .007), .083, .342, .094, .026, normal_x=1.0)
    placard_side("RudderTrim", -(wall_x(-.071, .272) - .007), -.071, .272, .078, .024, normal_x=1.0)

    # Port sidewall structural lightening-hole stiffener bar, test switch bank, & green map case (AP 1565J #41-#44)
    pw_bar = wall_x(-.02, .148)
    block("Port lightening frame bar", (-(pw_bar - .012), -.02, .148), (.014, .42, .042), paint, .003)
    for hy in (-.18, -.12, -.06, .00, .06, .12):
        rod("Lightening hole ring", (-(pw_bar - .018), hy, .148), (-(pw_bar - .021), hy, .148), .012, rubber, 12)
    # Green sheet-metal Map Case (#44, AP 1565J Fig. 2 & FOF port photo)
    mpw = wall_x(-.230, .200)
    block("Port map case", (-(mpw - .028), -.230, .200), (.050, .145, .132), paint, .007)
    block("Port map case lid", (-(mpw - .030), -.230, .268), (.054, .148, .012), rail, .003)
    # Electrical test switch box (Radiator / Supercharger / Oil Dilution) below trim wheel
    swp = wall_x(-.01, .092)
    block("Port test switch box", (-(swp - .022), -.01, .092), (.038, .120, .048), black, .004)
    for sy in (-.042, -.010, .022):
        block("Test switch cover", (-(swp - .042), sy, .092), (.008, .024, .030), black, .002)
        rod("Test switch pin", (-(swp - .046), sy, .092), (-(swp - .051), sy, .092), .004, alloy, 8)

    # Port cockpit access door with curved inner stiffener ribs, two-position catch, & wartime crowbar (#26/#29)
    dw = wall_x(-.171, .416)
    block("Door latch housing", (-(dw - .014), -.171, .416), (.028, .172, .037), paint)
    rod("Door release handle", (-(dw - .032), -.231, .420), (-(dw - .034), -.089, .432), .009, alloy, 14)
    dpw = wall_x(-.176, .352)
    block("Port access door pressing", (-(dpw - .010), -.176, .352), (.016, .348, .179), paint, .008)
    for dz_rib in (.308, .358):
        block("Port door stiffener rib", (-(dpw - .020), -.176, dz_rib), (.010, .326, .014), rail, .003)
    cbw = wall_x(-.180, .390)
    pipe("Crowbar", [(-(cbw - .024), -.341, .361), (-(cbw - .024), -.323, .382),
                     (-(cbw - .024), -.279, .390), (-(cbw - .024), -.074, .391),
                     (-(cbw - .028), -.041, .407)], .007, steel, 2)
    for yy in (-.284, -.085):
        block("Crowbar retaining clip", (-(cbw - .018), yy, .390), (.025, .021, .022), rail, .004)

    # -----------------------------------------------------------------------
    # Starboard circular "CHASSIS UP/DOWN" selector drum (#52), emergency
    # lowering lever, copper/brass hydraulic lines, corrugated oxygen hose,
    # TR.1143 radio controller, hand pump, & red canopy jettison ball
    # -----------------------------------------------------------------------
    gw = wall_x(.360, .248)
    # Bright machined light-alloy structural mounting bracket tying drum to starboard sidewall (FOF photo)
    block("Gear drum alloy bracket", (gw - .032, .358, .198), (.062, .072, .054), alloy, .004)
    # Iconic circular satin-black cylindrical rotary selector drum (axis along X!)
    smooth_shade(bevel(rod("Gear control gate", (gw - .016, .360, .258), (gw - .082, .360, .258),
                           .056, black, 36), .004, 2))
    # Central machined alloy hub & locknut on inboard face of drum
    rod("Gear drum axle boss", (gw - .080, .360, .258), (gw - .094, .360, .258), .016, alloy, 20)
    rod("Gear drum nut", (gw - .094, .360, .258), (gw - .101, .360, .258), .009, steel, 6)
    placard_side("GearGate", gw - .085, .360, .288, .084, .024, normal_x=-1.0)
    # Live rotary hydraulic chassis selector arm & turned reddish-brown Bakelite teardrop handle (FOF starboard photo)
    # Built vertical in neutral (0 deg) about the drum axle (gw - .055, .360, .258) so runtime rotates
    # -48 deg forward (UP gate) through +118 deg aft/lower (DOWN gate).
    chassis_pivot = (gw - .055, .360, .258)
    chassis_parts = [
        rod("Gear lever", (gw - .044, .360, .258), (gw - .078, .360, .344), .0065, steel, 18),
        rod("Gear lever collar", (gw - .076, .360, .339), (gw - .081, .360, .349), .009, alloy, 14),
        build_smooth_knob("Gear lever knob", gw - .086, .360, .360, .013, .013, .018, bakelite_brown),
    ]
    animated_specs.append(("ChassisSelector", chassis_parts, chassis_pivot, None))
    # Emergency CO2 undercarriage lowering lever (#56) directly below the drum
    block("Emergency gear box", (gw - .022, .300, .135), (.038, .062, .048), black, .004)
    rod("Emergency gear lever", (gw - .040, .300, .140), (gw - .068, .316, .178), .005, steel, 12)
    build_smooth_knob("Emergency gear knob", gw - .072, .320, .184, .010, .012, .010, bakelite_brown)
    # Twin curved copper/brass hydraulic lines sweeping cleanly from selector drum into footwell (FOF photo)
    for dy_p in (-.026, .016):
        smooth_pipe("Gear hydraulic copper line", [
            (gw - .042, .352 + dy_p, .206), (gw - .046, .392 + dy_p, .165),
            (gw - .036, .448 + dy_p, .148), (gw - .024, .512 + dy_p, .162),
            (gw - .014, .568, .192),
        ], .0045, brass, resolution=3)

    mw = wall_x(-.248, .200)
    block("Map pocket back", (mw - .016, -.248, .200), (.025, .236, .145), paint, .011)
    block("Map pocket rim", (mw - .030, -.248, .271), (.034, .245, .023), rail, .006)

    ow = wall_x(.052, .245)
    smooth_block("Oxygen regulator case", (ow - .032, .052, .245), (.060, .112, .119), rail, .010, segments=4)
    placard_side("OxygenValve", ow - .065, .052, .245, .082, .032, normal_x=-1.0)
    # Iconic corrugated rubber oxygen breathing hose curving cleanly along starboard wall (Kbely photo)
    oxy_pts = [
        (ow - .052, .052, .195), (ow - .062, .022, .148), (ow - .058, -.035, .136),
        (ow - .052, -.110, .165), (ow - .046, -.165, .238), (ow - .036, -.190, .305),
    ]
    smooth_pipe("Oxygen corrugated hose", oxy_pts, .011, bakelite_brown, resolution=3)
    smooth_pipe("Oxygen line", [(ow - .055, .08, .28), (ow - .065, .128, .26),
                                (ow - .058, .14, .12), (ow - .042, .04, .05)], .0055, brass, resolution=3)

    rw = wall_x(-.115, .353)
    smooth_block("TR radio control box", (rw - .040, -.115, .353), (.082, .126, .112), black, .012, segments=5)
    block("Radio face", (rw - .082, -.115, .353), (.012, .111, .095), panel, .003)
    placard_side("RadioTR", rw - .090, -.115, .330, .092, .026, normal_x=-1.0)
    for i in range(5):
        yy = -.156 + i * .020
        rod("Radio preset collar", (rw - .083, yy, .364), (rw - .095, yy, .364), .0075, steel, 16)
        rod("Radio preset", (rw - .095, yy, .364), (rw - .103, yy, .364), .005, black, 16)
    for yy in (-.157, -.076):
        pipe("Braided radio lead", [(rw - .058, yy, .306), (rw - .066, yy, .281),
                                    (rw - .055, yy + .015, .250), (rw - .022, yy + .045, .223),
                                    (wall_x(yy + .14, .200) - .008, yy + .14, .200)], .0045, rubber, 2)
        rod("Radio lead saddle", (rw - .055, yy + .015, .250),
            (rw - .075, yy + .015, .301), .004, steel, 12)

    sw = wall_x(-.340, .374)
    rod("Signal pistol port collar", (sw - .038, -.340, .374), (sw - .002, -.340, .374), .034, steel, 40)
    rod("Signal pistol port plug", (sw - .043, -.340, .374), (sw - .034, -.340, .374), .025, black, 32)

    pw = wall_x(.255, .125)
    block("Pump bracket", (pw - .032, .255, .125), (.070, .131, .062), rail, .008)
    rod("Hand pump cylinder", (pw - .048, .193, .139), (pw - .048, .369, .156), .018, steel, 36)
    smooth_pipe("Hand pump lever", [(pw - .053, .213, .141), (pw - .085, .199, .195),
                                    (pw - .097, .143, .230), (pw - .094, .105, .226)], .008, steel, resolution=4)
    rod("Pump lever grip", (pw - .097, .095, .225), (pw - .096, .144, .231), .012, black, 28)
    for yy in (.212, .332):
        pipe("Pump delivery line", [(pw - .044, yy, .148), (pw - .014, yy, .181),
                                    (pw - .004, yy - .020, .220), (wall_x(yy + .10, .249) - .002, yy + .10, .249)],
             .004, brass, 2)

    # Starboard canopy locking latch & red emergency jettison ball (iconic Mk IX detail)
    jw = wall_x(.14, .482)
    block("Canopy lock bracket", (jw - .012, .140, .482), (.026, .062, .022), rail, .003)
    rod("Canopy jettison rod", (jw - .018, .130, .482), (jw - .038, .165, .472), .004, silver, 16)
    build_smooth_knob("Canopy jettison ball", jw - .040, .168, .471, .013, .013, .013, red)
    placard_side("Jettison", wall_x(.140, .444) - .008, .140, .444, .084, .024, normal_x=-1.0)

    # -----------------------------------------------------------------------
    # SRBP resin seat, Sutton harness, control column & spade grip
    # -----------------------------------------------------------------------
    block("Seat pan", (0, -.331, .011), (.365, .347, .061), seat, .027)
    block("Seat back", (0, -.490, .177), (.361, .039, .330), seat, .016,
          (math.radians(9), 0, 0))
    block("Seat pad", (0, -.331, .054), (.318, .272, .038), pad, .017)
    block("Seat armour", (0, -.551, .302), (.382, .037, .530), rail, .022)
    block("Head pad", (0, -.512, .546), (.169, .081, .099), pad, .022)
    for s in (-1, 1):
        block("Seat bucket flange", (s * .181, -.323, .062), (.038, .322, .113), seat, .017)
        pipe("Seat height rail", [(s * .195, -.566, .439), (s * .195, -.551, .099),
                                  (s * .195, -.296, -.032)], .013, steel)
        w = s * .095
        ctrl = [(w, -.538, .488), (w, -.498, .355), (w + s * .014, -.474, .202),
                (w + s * .028, -.385, .076), (w + s * .030, -.274, .072)]
        path = []
        for a, b in zip(ctrl, ctrl[1:]):
            for k in range(3):
                f = k / 3.0
                path.append(tuple(u + f * (v - u) for u, v in zip(a, b)))
        path.append(ctrl[-1])
        verts = [(xx + off, yy, zz) for xx, yy, zz in path for off in (-.020, .020)]
        mesh("Sutton shoulder strap", verts,
             [(i, i + 1, i + 3, i + 2) for i in range(0, len(verts) - 2, 2)], webbing)
        for a, b in zip(ctrl, ctrl[1:]):
            for off in (-.016, .016):
                line = [(a[0] + off + f * (b[0] - a[0]), a[1] + .001 + f * (b[1] - a[1]),
                         a[2] + .001 + f * (b[2] - a[2])) for f in (0, 1)]
                strip("Sutton folded seam", line, .0022, .0023, pad)
                steps = max(1, int(math.dist(a, b) / .007))
                for i in range(steps):
                    f = (i + .5) / steps
                    p = tuple(u + f * (v - u) for u, v in zip(*line))
                    rivet("Harness stitch", p, (0, 1, 0), .00115, webbing)
        block("Sutton buckle", (w + s * .014, -.470, .202), (.046, .012, .027), steel)

    # Sculpted pleated rubber bellows gaiter (stays fixed to floor flange)
    build_pleated_boot("Column boot", 0.0, .266, -.080, .018, .068, .029, rubber)
    smooth_block("Column boot mounting flange", (0, .266, -.092), (.164, .150, .031), rail, .005, segments=4)

    # Articulated Spitfire control column (pitch fore/aft about floor pivot)
    # and column-top hinged spade grip (roll left/right about top pivot pin).
    col_pivot = (0.0, .266, -.054)
    spade_pivot = (0.0, .217, .254)
    column_parts = [
        rod("Control column", col_pivot, spade_pivot, .022, alloy, 28),
        # Machined roll-hinge clevis & fore-aft pivot pin at column top (AP 1565J / FOF / Kbely)
        disk("Column roll hinge boss", 0.0, .212, .254, .018, .028, steel, 20),
        disk("Column roll hinge bolt", 0.0, .196, .254, .007, .008, alloy, 6),
    ]
    # Twin flexible braided pneumatic hoses + alloy ferrules running down the control column (Kbely photo)
    for sx in (-.018, .018):
        column_parts.append(smooth_pipe("Column pneumatic hose", [
            (sx, .202, .258), (sx * 1.15, .196, .205),
            (sx * 1.25, .218, .120), (sx * 1.10, .246, .030), (sx * 0.90, .260, -.018),
        ], .0055, rubber, resolution=3))
        column_parts.append(rod("Column hose ferrule", (sx, .202, .246), (sx, .202, .262), .0075, alloy, 12))

    grip_y, grip_z = .204, .319
    spade_parts = [
        # High-res smooth sculpted Spitfire spade grip torus (64x20, subtle cord-wrapped grip swells)
        build_spade_ring("Spade grip casting", grip_y, grip_z, .069, .0125, black),
        # Articulated spade-grip yoke straddling the column-top roll hinge
        disk("Spade grip hinge collar", 0.0, grip_y, .254, .016, .018, black, 20),
        rod("Spade grip web", (0, grip_y, .253), (0, grip_y, .349), .011, alloy, 20),
        # Iconic large brushed light-alloy SAFE/FIRE gun-firing button housing at 11 o'clock (FOF photo!)
        smooth_block("Gun firing housing", (-.026, grip_y - .010, grip_z + .064), (.028, .034, .054),
                     alloy, .0045, segments=4, rotation=(0, math.radians(-16), 0)),
        smooth_block("Gun firing slide", (-.026, grip_y - .025, grip_z + .064), (.016, .010, .022),
                     steel, .0015, segments=2, rotation=(0, math.radians(-16), 0)),
        smooth_disk("Spade grip centre", 0, grip_y - .013, .340, .020, .016, black, n=32, edge=.0025),
        smooth_disk("Grip button guard", 0, grip_y - .023, .340, .012, .010, alloy, n=24, edge=.0015),
        build_smooth_knob("Grip button", 0, grip_y - .030, .340, .008, .006, .008, black),
        rod("Brake hand lever", (-.047, grip_y - .022, .295), (.031, grip_y - .031, .316), .0058, alloy, 20),
        rod("Brake lever pivot arm", (0, grip_y - .010, .300),
            (-.047, grip_y - .022, .295), .0045, steel, 14),
    ]
    animated_specs.extend([
        ("ControlColumn", column_parts, col_pivot, None),
        ("SpadeGrip", spade_parts, spade_pivot, "ControlColumn"),
    ])

    # -----------------------------------------------------------------------
    # Authentic RAF Mk II* Reflector Gunsight (Stores Ref 8B/2361, May 1944)
    # Mounted on the horizontal crossbar beneath the green windscreen arch:
    # pebbled-leather forehead crash pad, contoured alloy glass-clamp ears,
    # thick 45-deg combiner glass with green polished edge, bolted trunnion
    # yoke, twin scalloped range/wingspan drums, and coiled power lead.
    # -----------------------------------------------------------------------
    block("Sight deck", (0, .592, .622), (.172, .095, .024), rail, .005)
    # Connecting trunnion bridge tying sight body solidly to horizontal crossbar & sight deck
    block("Sight mounting yoke", (0, .534, .614), (.126, .078, .028), black, .005)
    for sx in (-.0505, .0505):  # clear of the clamp ring and on the flat of the lug
        disk("Sight yoke hex bolt", sx, .493, .614, .0060, .007, steel, 6)
        disk("Sight yoke bolt end", sx, .489, .614, .0034, .003, alloy, 14)
        disk("Sight yoke washer", sx, .4955, .614, .0075, .003, steel, 14)

    # Lower cylindrical optical column + twin scalloped range/wingspan drums (FOF photo)
    cylinder("Sight optical upper collar", (0, .506, .640), .042, .028, collection, black, vertices=32)
    # Engraved neck, clamp ring, range cone and base band; lettering and leather come from mk2_sight.py
    cylinder("Sight clamp ring", (0, .506, .6165), .0445, .019, collection, black, vertices=36)
    mesh("Sight range cone", *mk2_sight.cone(mk2_sight.RANGE_CONE), black)
    mesh("Sight base band", *mk2_sight.cone(mk2_sight.BASE_BAND), black)
    scale, share = mk2_sight.SCALE_HALF_ANGLE, 1 - mk2_sight.RANGE_SHARE
    for name, key, (cv, cf, cuv) in (
            ("Sight engraving", "Sight", mk2_sight.arc_card(mk2_sight.NECK, mk2_sight.NECK_HALF_ANGLE)),
            ("Sight range scale", "SightScales", mk2_sight.arc_card(mk2_sight.RANGE_CONE, scale, (share, 1))),
            ("Sight base scale", "SightScales", mk2_sight.arc_card(mk2_sight.BASE_BAND, scale, (0, share))),
            ("Sight pad leather", "SightPad", mk2_sight.pad_card())):
        smooth_shade(create_card(collection, name, cv, cf, dial, lambda vi, k=key, uv=cuv: band_uv(k, *uv[vi])))
    # Range drum over base drum, stacked tightly: rounded finger scallops between plain rims
    for dz, rad, n_teeth in ((.5880, .042, 28), (.5738, .0425, 28)):
        cylinder("Sight adjustment drum", (0, .506, dz), rad, .014, collection, black, vertices=48)
        for k in range(n_teeth):
            a = k * math.tau / n_teeth
            tx, ty = (rad - .0004) * math.cos(a), .506 + (rad - .0004) * math.sin(a)
            rod("Sight drum tooth", (tx, ty, dz - .005), (tx, ty, dz + .005), .0031, black, 8)
    cylinder("Sight lamp housing", (0, .506, .544), .031, .034, collection, black, vertices=28)
    cylinder("Sight lamp base cap", (0, .506, .526), .024, .008, collection, steel, vertices=24)

    # Braided power lead: one slack loop to starboard, from the socket round to the lamp housing (FOF photo)
    coil_pts = []
    for k in range(61):
        t = k / 60
        a, near = 2.06 + t * (3 * math.pi - 2.06), max(0.0, 1 - t * 4) ** 2
        rad_c = .034 + .003 * math.sin(a * 1.7) - .009 * near
        coil_pts.append((.086 + rad_c * math.cos(a), .546 + .002 * math.sin(a * 2) * (1 - t) + .022 * near,
                         .554 + rad_c * 1.08 * math.sin(a)))
    smooth_pipe("Sight power coil", coil_pts, .0022, bakelite_brown, resolution=2)
    disk("Sight power socket", .074, .572, .576, .012, .014, black, 16)
    rod("Sight power lead feed", (.034, .528, .554), (.050, .546, .556), .0024, bakelite_brown, 10)

    # Upper optical head casting, recessed condenser lens, & iconic pebbled leather forehead crash pad
    block("Reflector casting", (0, .504, .668), (.106, .092, .036), black, .008)
    smooth_block("Sight forehead crash pad", (0, .450, .670), (.112, .024, .036), pad, .007, segments=4)
    cylinder("Projector lens barrel", (0, .492, .687), .035, .012, collection, black, vertices=32)
    cylinder("Projector lens", (0, .492, .692), .028, .004, collection, glass, vertices=32)

    # Hooked cast-alloy clips on the lower half of the combiner glass (FOF photo: they end at 54 % of
    # its height). The pilot-side edge stays 3 mm in front of the glass all the way up.
    for s in (-1, 1):
        xx = s * .0545
        ear_pts = [
            (xx, .459, .668), (xx, .522, .668), (xx, .523, .694), (xx, .521, .712), (xx, .513, .726),
            (xx, .503, .7315), (xx, .492, .729), (xx, .480, .718), (xx, .4665, .705), (xx, .459, .694),
        ]
        # Extrude each clip 4 mm thick in X
        hw = .0020
        ev = [(p[0] - hw, p[1], p[2]) for p in ear_pts] + [(p[0] + hw, p[1], p[2]) for p in ear_pts]
        ne = len(ear_pts)
        ef = [tuple(range(ne)), tuple(range(2 * ne - 1, ne - 1, -1))] + [
            (i, (i + 1) % ne, ne + (i + 1) % ne, ne + i) for i in range(ne)
        ]
        mesh("Reflector bracket", ev, ef, black, smooth=False)
        disk("Reflector adjustment", xx + s * .004, .502, .679, .005, .005, steel, 14)

    # Spare sight bulb holder & dimmer rheostat tucked on glare deck behind sight
    block("Sight dimmer box", (.076, .588, .636), (.034, .038, .024), black, .004)
    disk("Sight dimmer knob", .076, .567, .638, .010, .010, black, 14)
    block("Spare bulb box", (-.074, .588, .636), (.030, .034, .020), rail, .004)

    def pane(name, corners):
        obj = mesh(name, corners, [(0, 1, 2, 3)], glass)
        uv = obj.data.uv_layers.new().data
        for i, coord in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
            uv[i].uv = coord
        live.append(obj)
        return obj

    refl_corners = [(-.054, .460, .696), (.054, .460, .696),
                    (.054, .534, .766), (-.054, .534, .766)]
    pane("ReflectorPane", refl_corners)
    # Visible polished green optical glass edge thickness along top & upper sides of combiner (FOF photo)
    rn = (Vector(refl_corners[1]) - Vector(refl_corners[0])).cross(
        Vector(refl_corners[3]) - Vector(refl_corners[0])).normalized()
    if rn.y > 0:
        rn = -rn
    refl_back = [tuple(Vector(p) - rn * 0.0045) for p in refl_corners]
    refl_edge_mat = material("CockpitReflectorEdge", (.12, .34, .24), .10, alpha=.52, double_sided=True)
    mesh("Reflector glass edge", [*refl_corners, *refl_back],
         [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], refl_edge_mat, smooth=False)

    # -----------------------------------------------------------------------
    # HoodPane, ArmourPane, QuarterPanes & true flat-section structural frames
    # snapped directly to MH434 Canopy BVH (zero round macaroni tubes!)
    # -----------------------------------------------------------------------
    y_rear = -0.262
    y_bow = 0.285
    ys = [y_rear + i / 52.0 * (y_bow - y_rear) for i in range(53)]
    rings = [sample_canopy_ring(yy, canopy_bvh, count=97, base_z=0.497) for yy in ys]

    # Armoured windscreen front flat corners snapped onto MH434 Canopy surface
    c_fl = snap_to_bvh((-0.132, 0.742, 0.678), canopy_bvh)
    c_fr = Vector((abs(c_fl.x), c_fl.y, c_fl.z))
    c_fl = Vector((-abs(c_fl.x), c_fl.y, c_fl.z))
    c_tl = snap_to_bvh((-0.112, 0.360, 0.925), canopy_bvh)
    c_tr = Vector((abs(c_tl.x), c_tl.y, c_tl.z))
    c_tl = Vector((-abs(c_tl.x), c_tl.y, c_tl.z))
    corners = [tuple(c_fl), tuple(c_fr), tuple(c_tr), tuple(c_tl)]

    # Thick laminated bulletproof front glass edge (visible bottle-green optical bevel!)
    pane_n = (c_fr - c_fl).cross(c_tl - c_fl).normalized()
    if pane_n.y > 0:
        pane_n = -pane_n  # inward toward pilot (-Y, -Z)
    armour_thick = 0.022  # visible 22 mm inner laminated optical glass bevel
    inner_glass = [Vector(v) + pane_n * armour_thick for v in corners]
    # Shrink inner face slightly by 4 mm toward pane centre to form a crisp polished chamfer
    g_center = sum(inner_glass, Vector((0, 0, 0))) / 4.0
    inner_chamfer = [p + (g_center - p).normalized() * 0.004 for p in inner_glass]
    armour_edge = material("CockpitArmourEdge", (.085, .28, .19), .14, alpha=.56, double_sided=True)
    mesh("Armour polished edges", [*corners, *inner_chamfer],
         [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)], armour_edge, smooth=False)

    # Structural cast/extruded alloy armoured-windscreen frame with bevelled shoulders
    # and a stepped darker painted-metal inner glazing flange (matches FOF windscreen close-up).
    frame_prof = [
        (-0.0135, 0.0000), (0.0135, 0.0000),
        (0.0155, 0.0035), (0.0145, 0.0135),
        (0.0108, 0.0165), (0.0096, 0.0220),
        (0.0068, 0.0245), (-0.0068, 0.0245),
        (-0.0096, 0.0220), (-0.0108, 0.0165),
        (-0.0145, 0.0135), (-0.0155, 0.0035),
    ]
    # Slim tucked glazing bead at the armoured-glass channel seam (no thick black bar)
    gasket_prof = [
        (-0.0024, 0.0005), (0.0024, 0.0005),
        (0.0028, 0.0035), (0.0016, 0.0048),
        (-0.0016, 0.0048), (-0.0028, 0.0035),
    ]
    ws_center = Vector((0.0, 0.55, 0.78))
    for i in range(4):
        a = Vector(corners[i])
        b = Vector(corners[(i + 1) % 4])
        # Build multi-point rail so the top bar arches subtly upward like the cast Mk IX brow
        pts_edge = []
        pts_seal = []
        n_seg = 12 if i == 2 else 6
        for k in range(n_seg + 1):
            t = k / n_seg
            p = a.lerp(b, t)
            if i == 2:  # top armoured brow arch: hug canopy surface subtly upward at centre
                arch_lift = Vector((0.0, -0.005 * math.sin(math.pi * t), 0.011 * math.sin(math.pi * t)))
                p = snap_to_bvh(p + arch_lift, canopy_bvh)
            pts_edge.append(p)
            # Thin rubber glazing bead tucked neatly into the glass-edge channel
            to_c = (ws_center - p)
            to_c_plane = (to_c - pane_n * to_c.dot(pane_n)).normalized()
            pts_seal.append(p + to_c_plane * 0.0132 + pane_n * 0.0015)
        swept_section("Windscreen armour extrusion", pts_edge, frame_prof, lambda _p: pane_n,
                      rail, split_deg=26.0, flange_mat=flange, flange_edges=(8, 9, 10))
        swept_section("Windscreen sealing strip", pts_seal, gasket_prof, lambda _p: pane_n, rubber, split_deg=35.0)
        # Prominent machined hex socket bolts along the cast armoured windscreen frame (FOF photo)
        bolt_fracs = (.12, .30, .50, .70, .88) if i in (1, 3) else (.16, .50, .84)
        for f in bolt_fracs:
            idx = int(round(f * n_seg))
            bp = pts_edge[idx] + pane_n * 0.024
            disk("Windscreen hex bolt", bp.x, bp.y, bp.z, .0038, .0045, alloy, 6)

    # Compact bolted corner splice gussets hugging the top-left & top-right windscreen frame junctions
    for s in (-1, 1):
        ct = c_tr if s > 0 else c_tl
        g_pts = [
            ct + pane_n * 0.016 + Vector((s * 0.008, -0.004, 0.006)),
            ct + pane_n * 0.016 + Vector((s * 0.006, -0.002, -0.024)),
            ct + pane_n * 0.016 + Vector((-s * 0.016, 0.010, -0.028)),
            ct + pane_n * 0.016 + Vector((-s * 0.026, 0.004, 0.004)),
        ]
        g_back = [p - pane_n * 0.006 for p in g_pts]
        mesh("Windscreen corner gusset", [*g_pts, *g_back],
             [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)],
             rail, smooth=False)
        for gp in (g_pts[0], g_pts[2], g_pts[3]):
            disk("Gusset hex bolt", gp.x, gp.y - .002, gp.z, .0028, .0038, alloy, 6)

    # Lower armoured windscreen mounting bolts on left & right foot pads
    for sx in (-abs(c_fl.x) + .007, abs(c_fl.x) - .007):
        for ss in (-1, 1):
            rod("Armour mount bolt", (sx, c_fl.y - .012, c_fl.z + .004 + ss * .007),
                (sx, c_fl.y - .025, c_fl.z + .004 + ss * .007), .0036, silver, 8)

    # Compact streamlined Spitfire external/top-bow rear-view mirror (FOF / wartime Mk IX)
    # Aerodynamic painted teardrop shell tapering forward + slim flat twin-bolt stem
    mirror_z_base = c_tr.z + .008
    # Slim flat alloy mounting bracket straddling the top arch (not a fat cylinder!)
    block("Mirror mounting stem", (0.0, c_tr.y - .004, mirror_z_base + .014),
          (.014, .010, .034), rail, .002, (math.radians(-12), 0, 0))
    for mx in (-.010, .010):
        disk("Mirror mount bolt", mx, c_tr.y - .009, mirror_z_base + .001, .0026, .004, alloy, 6)
    # Sculpted streamlined aerodynamic mirror housing (width 88 mm x height 26 mm x length 42 mm)
    mir_cy = c_tr.y - .006
    mir_cz = mirror_z_base + .032
    mir_rings = []
    n_mir = 24
    # Rear bezel -> mid bulge -> forward streamlined teardrop nose
    for dy, rx, rz in (
        (-.012, .042, .013), (-.008, .044, .014), (.002, .042, .014),
        (.014, .034, .012), (.024, .021, .008), (.031, .007, .003),
    ):
        ring_m = []
        for j in range(n_mir):
            a = math.tau * j / n_mir
            ca, sa = math.cos(a), math.sin(a)
            # Soft superellipse cross-section (rectangular-oval Spitfire mirror housing)
            ex = math.copysign(abs(ca) ** 0.72, ca) * rx
            ez = math.copysign(abs(sa) ** 0.72, sa) * rz
            ring_m.append((ex, mir_cy + dy, mir_cz + ez))
        mir_rings.append(ring_m)
    m_verts = [p for r in mir_rings for p in r]
    m_faces = [
        (i * n_mir + j, i * n_mir + (j + 1) % n_mir, (i + 1) * n_mir + (j + 1) % n_mir, (i + 1) * n_mir + j)
        for i in range(len(mir_rings) - 1) for j in range(n_mir)
    ]
    m_faces.append(tuple(range(n_mir - 1, -1, -1)))
    m_faces.append(tuple((len(mir_rings) - 1) * n_mir + j for j in range(n_mir)))
    mesh("Mirror casting", m_verts, m_faces, rail, smooth=True)
    # Thin chamfered black bezel backing & dedicated live UV-mapped MirrorPane angled -6 deg toward pilot eye
    reflector_metal = material("CockpitMirror", (.14, .15, .15), .32, .40)
    block("Mirror silvered face", (0.0, mir_cy - .0095, mir_cz), (.078, .003, .023),
          reflector_metal, .0015, (math.radians(-6), 0, 0))
    tilt = math.radians(-6.0)
    ct, st = math.cos(tilt), math.sin(tilt)
    hw_m, hh_m = .0375, .0102
    my_c = mir_cy - .0142
    # Apply exact X rotation by -6 deg: (x, y_local, z_local) -> (x, -z_local*st, z_local*ct)
    # so the top edge tilts forward (+Y) and the pane faces cleanly downward toward the pilot eye.
    mir_corners = [
        (-hw_m, my_c + hh_m * st, mir_cz - hh_m * ct),
        (hw_m, my_c + hh_m * st, mir_cz - hh_m * ct),
        (hw_m, my_c - hh_m * st, mir_cz + hh_m * ct),
        (-hw_m, my_c - hh_m * st, mir_cz + hh_m * ct),
    ]
    mirror_pane = mesh("MirrorPane", mir_corners, [(0, 1, 2, 3)], reflector_metal)
    mir_uv = mirror_pane.data.uv_layers.new().data
    for i, coord in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        mir_uv[i].uv = coord
    live.append(mirror_pane)

    def skin(name, ring_list):
        n = len(ring_list[0])
        return mesh(name, [v for ring in ring_list for v in ring],
                    [(i * n + j, i * n + j + 1, (i + 1) * n + j + 1, (i + 1) * n + j)
                     for i in range(len(ring_list) - 1) for j in range(n - 1)], glass, True)

    armour_bow = [
        min(rings[-1], key=lambda point: abs(point[0] - c_tl.x)),
        min(rings[-1], key=lambda point: abs(point[0] - c_tr.x)),
    ]
    armour = mesh("ArmourPane", [*corners, *armour_bow],
                  [(0, 1, 2, 3), (3, 2, 5, 4)], glass)
    armour_uv = armour.data.uv_layers.new().data
    for index, coord in enumerate(((0, 0), (1, 0), (1, 1), (0, 1), (0, 1), (1, 1))):
        armour_uv[index].uv = coord
    live.append(armour)
    live.append(skin("HoodPane", rings))

    # Stepped stamped-alloy U-channel sliding-hood arch bows with bevelled painted-metal
    # shoulders and a darker painted-metal inner return flange (replaces flat strip + black bar).
    bow_prof = [
        (-0.0105, 0.0000), (0.0105, 0.0000),
        (0.0120, 0.0025), (0.0112, 0.0085),
        (0.0072, 0.0105), (0.0064, 0.0155),
        (0.0038, 0.0175), (-0.0038, 0.0175),
        (-0.0064, 0.0155), (-0.0072, 0.0105),
        (-0.0112, 0.0085), (-0.0120, 0.0025),
    ]
    # Thin tucked weatherseal inside the glass mating seam (never a protruding hard black band)
    seal_prof = [
        (-0.0020, 0.0000), (0.0020, 0.0000),
        (0.0020, 0.0028), (-0.0020, 0.0028),
    ]
    hood_frame_parts = []
    for sec_idx, section in enumerate((rings[0], rings[-1])):
        sec_y = section[len(section) // 2][1]
        arch_center = Vector((0.0, sec_y, 0.50))
        bow_obj = swept_section("Hood slim alloy bow", section, bow_prof,
                                lambda p, c=arch_center: (c - p).normalized(), rail, split_deg=26.0,
                                flange_mat=flange, flange_edges=(4, 5, 6, 7, 8))
        seal_pts = [Vector(p) + (arch_center - Vector(p)).normalized() * 0.0055 + Vector((0, -0.0045, 0))
                    for p in section]
        seal_obj = swept_section("Hood seal", seal_pts, seal_prof,
                                 lambda p, c=arch_center: (c - p).normalized(), rubber, split_deg=35.0)
        if sec_idx == 0:
            hood_frame_parts.extend([bow_obj, seal_obj])
        for i in range(4, len(section) - 4, 6):
            p = Vector(section[i])
            in_n = (arch_center - p).normalized()
            rp = p + in_n * 0.0176
            rv = rivet("Hood bow fastening", tuple(rp), tuple(in_n), .0027, alloy)
            if sec_idx == 0:
                hood_frame_parts.append(rv)

    quarters = []
    # Flat-section bevelled quarter-light mullion/sill extrusion & C-channel hood slide track
    quarter_prof = [
        (-0.010, 0.000), (0.010, 0.000),
        (0.011, 0.004), (0.011, 0.013),
        (0.008, 0.015), (-0.008, 0.015),
        (-0.011, 0.013), (-0.011, 0.004),
    ]
    # True machined C-channel sliding hood guide rail (upper lip, slide groove, lower flange)
    track_prof = [
        (-0.009, 0.000), (0.009, 0.000),
        (0.009, 0.015), (0.005, 0.015),
        (0.005, 0.006), (-0.005, 0.006),
        (-0.005, 0.015), (-0.009, 0.015),
    ]
    for s in (-1, 1):
        top = Vector(corners[2 if s > 0 else 3])
        foot = Vector(corners[1 if s > 0 else 0])
        side_ring = rings[-1] if s > 0 else rings[-1][::-1]
        end = [Vector(p) for p in side_ring[:len(side_ring) // 2 + 1]]
        upper = min(range(len(end)), key=lambda k: abs(end[k].x - top.x))
        end = end[:upper + 1]
        start = [foot.lerp(top, i / (len(end) - 1)) for i in range(len(end))]
        ribs = []
        for k in range(33):
            t = k / 32.0
            row = []
            for j, (a, b) in enumerate(zip(start, end)):
                guess = a.lerp(b, t) + Vector((s * .030 * math.sin(math.pi * t) * math.sin(math.pi * j / (len(end) - 1)), 0, 0))
                if k == 0:
                    snapped = snap_to_bvh(a, canopy_bvh) if j not in (0, len(end) - 1) else a
                elif k == 32:
                    snapped = b
                else:
                    snapped = snap_to_bvh(guess, canopy_bvh)
                row.append(tuple(snapped))
            ribs.append(row)
        quarters.append(skin("Perspex quarter", ribs))
        for edge_idx, edge in enumerate(([row[0] for row in ribs], [row[-1] for row in ribs])):
            swept_section("Windscreen quarter extrusion", edge, quarter_prof,
                          lambda p, sg=s: Vector((-sg * 0.85, -0.15, -0.50)).normalized(), rail, split_deg=30.0)
            # Rivets/bolts along quarter-light header and sill frames (FOF windscreen photo)
            for ri in range(3, len(edge) - 3, 5):
                ep = Vector(edge[ri])
                in_n = Vector((-s * 0.85, -0.15, -0.50)).normalized()
                rivet("Quarter frame bolt", tuple(ep + in_n * 0.0155), tuple(in_n), .0025, alloy)
        track_pts = [ring[0 if s > 0 else -1] for ring in rings]
        swept_section("Canopy slide track", track_pts, track_prof,
                      lambda _p, sg=s: Vector((-sg, 0.0, 0.0)), alloy, split_deg=28.0)
        # Machined hood runner shoes riding inside the C-channel guide rail
        for ty in (-.22, .02, .24):
            tp = min(track_pts, key=lambda pt: abs(pt[1] - ty))
            shoe = block("Hood runner shoe", (tp[0] - s * .009, tp[1], tp[2] + .003),
                         (.012, .036, .011), steel, .002)
            hood_frame_parts.append(shoe)
        base = [Vector(row[0]) for row in ribs]
        wall_top = []
        for p in base:
            t_fwd = max(0.0, min(1.0, (p.y - .58) / .16))
            z_lo = .486 + (.585 - .486) * t_fwd
            x_lim = min(wall_x(min(p.y, .66), .490), abs(p.x) + .018)
            wall_top.append((s * x_lim, min(p.y, .745), min(z_lo, p.z - .010)))
        skin_thickness(mesh("Windscreen sill fairing", [tuple(p) for p in base] + wall_top,
                            [(i, i + 1, len(base) + i + 1, len(base) + i)
                             for i in range(len(base) - 1)], rail, True), .004)
        # Seal lower forward windscreen sill corner wedge against glare shield & deck fairing
        corner_a = base[0]
        corner_b = Vector(wall_top[0])
        corner_c = Vector((s * max(0.08, abs(corner_b.x) - .075), min(corner_a.y, .742), corner_b.z - .015))
        corner_d = Vector((s * max(0.08, abs(corner_a.x) - .065), min(corner_a.y, .742), corner_a.z - .010))
        skin_thickness(mesh("Windscreen sill fairing corner",
                            [tuple(corner_a), tuple(corner_b), tuple(corner_c), tuple(corner_d)],
                            [(0, 1, 2, 3) if s > 0 else (3, 2, 1, 0)], rail, False), .005)
    animated_specs.append(("CockpitHoodFrame", hood_frame_parts, (0.0, 0.0, 0.0), None))
    # Card audit (cockpit_card_audit): every atlas card and needle must face the pilot eye
    # and read upright and unmirrored at 1:1 texels; the build fails otherwise. Placards and
    # rectangular faces are painted at plate aspect in spitfire_dial_atlas.py and built with
    # create_card() (authored winding); it inspects, never edits.
    audit_cards(
        [(obj, "eye", "needle" if obj.name.startswith("Needle") else "card")
         for obj in collection.objects
         if obj.type == "MESH" and (dial in list(obj.data.materials)
                                    or (ink in list(obj.data.materials) and len(obj.data.polygons) == 1))],
        pilot_eye_blender("spitfire-mk2a"), "spitfire-mk2a", fail=True)
    live.append(join_cockpit_meshes("QuarterPanes", quarters, collection))
    live.append(join_cockpit_meshes("GaugeGlazing", glazing, collection))

    # Bake edge geometry before batching; preserve each moving part's pivot.
    for obj in list(collection.objects):
        bpy.context.view_layer.objects.active = obj
        for mod in list(obj.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)

    animated_part_set = {p for _, parts, _, _ in animated_specs for p in parts}
    animated_nodes: dict[str, bpy.types.Object] = {}
    animated_pivots: dict[str, Vector] = {}
    for node_name, parts, pivot, parent_name in animated_specs:
        pivot_vec = Vector(pivot)
        joined = join_cockpit_meshes(node_name, parts, collection)
        # Apply EdgeSplit modifier added by join_cockpit_meshes before shifting pivot
        bpy.context.view_layer.objects.active = joined
        for mod in list(joined.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)
        # Convert world-space vertices into local pivot space
        mw = joined.matrix_world.copy()
        for v in joined.data.vertices:
            v.co = (mw @ v.co) - pivot_vec
        joined.matrix_world.identity()
        if parent_name is not None:
            parent_obj = animated_nodes[parent_name]
            joined.parent = parent_obj
            joined.location = pivot_vec - animated_pivots[parent_name]
        else:
            joined.location = pivot_vec
        animated_nodes[node_name] = joined
        animated_pivots[node_name] = pivot_vec
        live.append(joined)

    static = [obj for obj in collection.objects if obj not in live and obj not in animated_part_set]
    structure = join_cockpit_meshes("CockpitStructure", static, collection)
    bpy.context.view_layer.objects.active = structure
    for mod in list(structure.modifiers):
        bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.context.view_layer.update()

    # Build a combined world-space BVH (static structure + neutral animated controls)
    # so ContactAO UV2 is accurate across both static and animated assemblies.
    ao_targets = [structure, *animated_nodes.values()]
    bvh_verts = []
    bvh_tris = []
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

    output.parent.mkdir(parents=True, exist_ok=True)
    export_glb(str(output), list(collection.objects))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", help="dial atlas PNG; drawn with spitfire_mk2a_dial_atlas.py when omitted")
    parser.add_argument("--output", type=Path, default=Path(
        "game/assets/aircraft/spitfire-mk2a/model/spitfire-mk2a_cockpit.glb"))
    parser.add_argument("--exterior", type=Path, default=Path(
        "game/assets/aircraft/spitfire-mk2a/model/spitfire-mk2a_lod0.glb"))
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    if not args.atlas:  # Pillow lives in the system Python, not in Blender's
        args.atlas = str(Path("build/spitfire_mk2a_atlas.png").resolve())
        Path(args.atlas).parent.mkdir(exist_ok=True)
        subprocess.run(["python3", str(Path(__file__).with_name("spitfire_mk2a_dial_atlas.py")), args.atlas], check=True)
    build(args.atlas, args.output, args.exterior)
