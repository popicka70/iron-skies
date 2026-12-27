"""Close the see-through patches of an aircraft's skin before it is saved (spec 0119).

The game culls the back faces of every ``airframe`` material, so skin that is seen from behind is a
hole. ``close_skin()`` looks at the open scene exactly as ``tools/check_airframe_skin.py`` does and
repairs each patch it finds:

* a shell that is wound inside out (a cove, a tip cap) is turned round. Its paint was baked for the
  wrong side, so each face takes the paint of the nearest visible skin that faces the same way. Shells
  of the fuselage are never turned: the crew sees the other side of a cockpit sill;
* any other sheet seen from behind gets a reversed twin of every face in view. The patch is drawn again
  four times finer for this: a narrow face that covers no pixel of the check would leave a torn edge. A
  twin that lies against painted skin takes the paint of that skin, the others (the inside of an open
  shell) keep their own.

Builders call it right before they save the .blend. On a scene without patches it does nothing. For a
shipped aircraft the same repair runs on its .blend, which keeps the baked UV atlas and the textures:

    flock /tmp/iron-skies-blender.lock blender -b --python tools/blender/skin_closure.py -- ju87d [...]
"""

from __future__ import annotations

import os
import sys
from collections import defaultdict

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.geometry import closest_point_on_tri, barycentric_transform

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path[:0] = [os.path.join(ROOT, "tools"), os.path.dirname(os.path.abspath(__file__))]
from check_airframe_skin import SKIP, SCALE, VIEWS, draw, find_patches  # noqa: E402

MIN_CM2 = 40.0  # half the size the check reports, so a repaired aircraft keeps a margin
FLIP_RATIO = 4.0  # a shell seen from behind this many times more than from the front is inside out
FLAT = 0.9  # |sum of area vectors| / area above this: a sheet, which has no inside
MATCH_M = 0.15  # a twin this close to visible skin with the same outlook is part of that surface
FINE = 4 * SCALE  # pixels per metre for the faces of one patch
EDGE_M = 0.03  # looked at around a patch
ROUNDS = 6  # a closed patch can uncover another behind it


def _triangles() -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """World triangles in the glTF frame, culled flag, object name, polygon index."""
    tris, culled, names, polys = [], [], [], []
    for o in sorted((o for o in bpy.data.objects if o.type == "MESH" and o.data.polygons), key=lambda o: o.name):
        if any(s in o.name for s in SKIP):
            continue
        me = o.data
        me.calc_loop_triangles()
        co = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get("co", co)
        world = np.array(o.matrix_world)
        co = co.reshape(-1, 3) @ world[:3, :3].T + world[:3, 3]
        idx = np.empty(len(me.loop_triangles) * 3, int)
        me.loop_triangles.foreach_get("vertices", idx)
        poly = np.empty(len(me.loop_triangles), int)
        me.loop_triangles.foreach_get("polygon_index", poly)
        mat = np.empty(len(me.polygons), int)
        me.polygons.foreach_get("material_index", mat)
        skin = np.array([bool(m) and "airframe" in m.name.lower() for m in me.materials] or [False])
        t = co[idx.reshape(-1, 3)][:, :, [0, 2, 1]] * (1.0, 1.0, -1.0)
        tris.append(t)
        culled.append(skin[np.minimum(mat[poly], len(skin) - 1)])
        names.append(np.full(len(t), o.name, dtype=object))
        polys.append(poly)
    return tuple(np.concatenate(x) for x in (tris, culled, names, polys))


def _shells(tri: np.ndarray, names: np.ndarray) -> np.ndarray:
    """Shell number per triangle: joined over edges that two consistently wound triangles share."""
    _, ids = np.unique(np.round(tri.reshape(-1, 3) / 2e-4).astype(np.int64), axis=0, return_inverse=True)
    edges = defaultdict(list)
    for i, (p, q, r) in enumerate(ids.reshape(-1, 3)):
        for u, v in ((p, q), (q, r), (r, p)):
            if u != v:
                edges[(names[i], min(u, v), max(u, v))].append((i, u < v))
    parent = list(range(len(tri)))

    def root(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for e in edges.values():
        if len(e) == 2 and e[0][1] != e[1][1]:
            parent[root(e[0][0])] = root(e[1][0])
    return np.array([root(i) for i in range(len(tri))])


def _behind(tri: np.ndarray, culled: np.ndarray, view: str, box: np.ndarray) -> np.ndarray:
    """Triangles of skin that are seen from behind inside ``box`` (metres, in the plane of the view)."""
    plane = tri[:, :, list(VIEWS[view][:2])]
    near = np.nonzero(((plane.max(1) > box[:, 0] - EDGE_M) & (plane.min(1) < box[:, 1] + EDGE_M)).all(1))[0]
    face, front = draw(tri[near], view, FINE)
    lo = plane[near].min((0, 1))
    (x0, x1), (y0, y1) = np.maximum(((box + [-EDGE_M, EDGE_M] - lo[:, None]) * FINE + 5).astype(int), 0)
    i, n = np.unique(face[y0:y1 + 1, x0:x1 + 1], return_counts=True)
    i = i[(i >= 0) & (n >= 4)]
    return near[i[~front[i] & culled[near[i]]]]


def _edit(name: str, flip: set[int], twin: set[int]) -> None:
    me = bpy.data.objects[name].data
    normals = None
    if me.has_custom_normals:  # kept as they are; turned faces get theirs reversed
        old = np.empty(len(me.loops) * 3)
        me.corner_normals.foreach_get("vector", old)
        normals = {(p.index, me.loops[i].vertex_index): old[3 * i:3 * i + 3] for p in me.polygons for i in p.loop_indices}
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    source_face = bm.faces.layers.int.new("closure_face")
    source_vert = bm.verts.layers.int.new("closure_vert")
    for elements, layer in ((bm.faces, source_face), (bm.verts, source_vert)):
        for e in elements:
            e[layer] = e.index
    turned = [bm.faces[i] for i in sorted(flip)]
    if twin:
        copy = bmesh.ops.duplicate(bm, geom=[bm.faces[i] for i in sorted(twin)])
        turned += [g for g in copy["geom"] if isinstance(g, bmesh.types.BMFace)]
    bmesh.ops.reverse_faces(bm, faces=turned)
    custom = None
    if normals is not None:
        reverse = set(turned)
        custom = [normals[f[source_face], loop.vert[source_vert]] * (-1.0 if f in reverse else 1.0)
                  for f in bm.faces for loop in f.loops]
    bm.faces.layers.int.remove(source_face)
    bm.verts.layers.int.remove(source_vert)
    bm.to_mesh(me)
    bm.free()
    if custom is not None:
        me.normals_split_custom_set(custom)
    me.update()


def _repaint(name: str, faces: set[int], tri: np.ndarray, usable: np.ndarray, names: np.ndarray,
             reach: float = np.inf) -> None:
    """Point the UVs of turned faces at the nearest ``usable`` skin with the same outlook."""
    source = np.nonzero(usable)[0]
    normal = np.cross(tri[source, 1] - tri[source, 0], tri[source, 2] - tri[source, 0])
    normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-12)[:, None]
    centre = tri[source].mean(1)
    radius = np.linalg.norm(tri[source] - centre[:, None], axis=2).max(1)
    first = {n: int(np.nonzero(names == n)[0][0]) for n in set(names[source])}
    o = bpy.data.objects[name]
    uv = o.data.uv_layers.active.data
    to_gltf = np.array(((1, 0, 0), (0, 0, 1), (0, -1, 0)), float)
    world = to_gltf @ np.array(o.matrix_world)[:3]
    turn = world[:, :3]
    for index in sorted(faces):
        poly = o.data.polygons[index]
        c = world @ np.array((*poly.center, 1.0))
        n = turn @ np.array(poly.normal)
        near = np.linalg.norm(centre - c, axis=1) - radius
        near[normal @ (n / max(np.linalg.norm(n), 1e-12)) < 0.5] = np.inf
        best = None
        for k in np.argsort(near)[:80]:
            if not np.isfinite(near[k]) or (best and near[k] > best[0]):
                break
            corners = [Vector(v) for v in tri[source[k]]]
            distance = (closest_point_on_tri(Vector(c), *corners) - Vector(c)).length
            if best is None or distance < best[0]:
                best = (distance, k, corners)
        if best is None or best[0] > reach:
            continue
        _, k, corners = best
        i = source[k]
        other = bpy.data.objects[names[i]].data
        loops = other.loop_triangles[i - first[names[i]]].loops
        painted = [Vector((*other.uv_layers.active.data[li].uv, 0.0)) for li in loops]
        middle = sum(corners, Vector()) / 3
        anchor = closest_point_on_tri(Vector(c), *corners).lerp(middle, 0.1)
        # A small copy of the face around the anchor: one colour, but UVs that still span a tangent frame.
        size = max((Vector(world @ np.array((*o.data.vertices[v].co, 1.0))) - Vector(c)).length for v in poly.vertices)
        shrink = min(1.0, 0.004 / max(size, 1e-6))
        for li in poly.loop_indices:
            co = o.data.vertices[o.data.loops[li].vertex_index].co
            at = anchor + (Vector(world @ np.array((*co, 1.0))) - Vector(c)) * shrink
            uv[li].uv = barycentric_transform(at, *corners, *painted).xy


def close_skin() -> int:
    """Repair the open scene; returns the number of triangles added."""
    bpy.context.view_layer.update()
    added = 0
    repaired: dict[str, set[int]] = defaultdict(set)
    windows: list[tuple[str, np.ndarray]] = []  # every patch found so far: looked at until it is closed
    for _ in range(ROUNDS):
        tri, culled, names, polys = _triangles()
        before = len(tri)
        drawn = {v: draw(tri, v) for v in VIEWS}
        windows += [(v, p[4]) for v in VIEWS for p in find_patches(tri, culled, names, v, MIN_CM2, drawn[v]) if len(p[3])]
        bad = [_behind(tri, culled, *w) for w in windows]
        seen = np.zeros((len(tri), 2))
        for face, front in drawn.values():
            i, n = np.unique(face[face >= 0], return_counts=True)
            seen[i, front[i].astype(int)] += n
        faces = np.unique(np.concatenate([*bad, np.empty(0, int)])).astype(int)
        faces = faces[[not names[i].startswith("Gear") for i in faces]]  # a gear door has a lining behind its skin (build_gear.py)
        if not len(faces):
            break
        shell = _shells(tri, names)
        area = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        flip, twin = defaultdict(set), defaultdict(set)
        for s in np.unique(shell[faces]):
            member = shell == s
            back, fore = seen[member].sum(0)
            flat = np.linalg.norm(area[member].sum(0)) / np.linalg.norm(area[member], axis=1).sum()
            inverted = flat < FLAT and back > FLIP_RATIO * fore and culled[member].all() \
                and not names[np.argmax(member)].startswith("Fuselage")
            chosen = np.nonzero(member)[0] if inverted else faces[member[faces]]
            for i in chosen:
                (flip if inverted else twin)[names[i]].add(int(polys[i]))
            print(f"[skin] {names[chosen[0]]}: {'turned round' if inverted else 'twinned'} {len(chosen)} triangles "
                  f"of a {member.sum()}-triangle shell")
        twins = {}
        for name in sorted(set(flip) | set(twin)):
            polygons = bpy.data.objects[name].data.polygons
            count = len(polygons)
            _edit(name, flip[name], twin[name] - flip[name])
            twins[name] = set(range(count, len(bpy.data.objects[name].data.polygons)))  # appended by _edit
            repaired[name] |= flip[name] | twins[name]
        tri, culled, names, polys = _triangles()
        usable = culled & np.array([p not in repaired.get(n, ()) for n, p in zip(names, polys)])
        front_seen = np.zeros(len(tri), bool)
        for v in VIEWS:
            face, front = draw(tri, v)
            i = np.unique(face[face >= 0])
            front_seen[i[front[i]]] = True
        for name in twins:
            _repaint(name, flip[name], tri, usable & front_seen, names)
            _repaint(name, twins[name], tri, usable & front_seen, names, MATCH_M)
        added += len(tri) - before
    print(f"[skin] {added} triangles added")
    return added


def _repair_shipped(aircraft: str) -> None:
    import aircraft_common
    from wave3_builder_lib import export_aircraft_glb

    blend = os.path.join(ROOT, "art/aircraft", aircraft, f"{aircraft}.blend")
    glb = os.path.join(ROOT, "game/assets/aircraft", aircraft, "model", f"{aircraft}_lod0.glb")
    bpy.ops.wm.open_mainfile(filepath=blend)
    for img in bpy.data.images:  # some scenes still name the worktree they were built in
        if img.source == "FILE" and not img.packed_file and not os.path.exists(bpy.path.abspath(img.filepath)):
            path = os.path.join(os.path.dirname(glb), "textures", os.path.basename(img.filepath))
            if not os.path.exists(path):
                raise FileNotFoundError(f"{aircraft}: texture {path}")
            img.filepath = bpy.path.relpath(path)
            img.reload()
    close_skin()
    bpy.ops.wm.save_mainfile()
    module = aircraft.replace("-", "_")
    names = {"ju52_3m": "ju52", "fw190_d9": "fw190d", "fw190_a8": "fw190", "p51d_25": "p51d", "p47d_25": "p47d",
             "tempest_v": "tempest", "typhoon_1b": "typhoon", "he111_h16": "he111", "bf109_g6": "bf109"}
    source = open(os.path.join(ROOT, "tools/blender", f"build_{names.get(module, module)}.py")).read()
    if "export_aircraft_glb(OUT_GLB)" in source:
        export_aircraft_glb(glb)
        return
    # As export_glb() does, but the parts sidecar stays: its names exist only during a full build.
    objects = [o for o in bpy.data.objects if o.type in ("MESH", "EMPTY")]
    for o in objects:
        if o.type == "MESH" and "_PART_ID" in o.data.attributes:
            o.data.attributes.remove(o.data.attributes["_PART_ID"])
    aircraft_common.select_only(objects)
    aircraft_common._export_gltf(glb, "EXPORT")


if __name__ == "__main__":
    for aircraft_id in sys.argv[sys.argv.index("--") + 1:]:
        _repair_shipped(aircraft_id)
