"""Bring the open edge of a loose sheet of skin down to the skin below it: ``[[lay]]`` in ``gear.toml``, used by ``build_gear.py``.

A fairing that is a sheet of its own can end in the air above the hull. No outside view shows the gap, but a pilot who looks back sees the
sky between the two sheets (La-7; ``tools/check_spine_slits.py`` finds it).

What stands above the skin at the edge is taken away towards the edge, at the same place across the sheet, so the rest of the shape stays.
The sheet ends ``LIFT`` above the skin, as thick as a real plate, and a lip closes that step. It must not lie closer: the skin below carries the
shade that was baked under the sheet, and its facets would come through as dark teeth.
100% original builder (Protected ADR-0015).
"""

from __future__ import annotations

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.interpolate import poly_3d_calc

LIFT = .002    # height of the sheet above the skin at its edge
BURY = .0005   # depth below the skin that its flanks keep
LIP = .002     # depth of the lower edge of the lip


def parts_of(polygons, place: list[int]) -> tuple[list[int], dict[tuple[int, int], int]]:
    """The loose part of every polygon (a number), and how many polygons use each side; vertices are joined by ``place``."""
    group = list(range(len(place)))

    def root(i: int) -> int:
        while group[i] != i:
            group[i] = group[group[i]]
            i = group[i]
        return i

    sides: dict[tuple[int, int], int] = {}
    for p in polygons:
        ring = [place[i] for i in p.vertices]
        for i, j in zip(ring, ring[1:] + ring[:1]):
            group[root(i)] = root(j)
            key = (min(i, j), max(i, j))
            sides[key] = sides.get(key, 0) + 1
    return [root(place[p.vertices[0]]) for p in polygons], sides


def lay_sheet(o: bpy.types.Object, edge: float, start: float) -> str:
    """Lay the loose sheets of ``o`` down between y = ``start`` and their open edge at y <= ``edge``; the largest part is the skin below."""
    me, m, back = o.data, o.matrix_world.copy(), o.matrix_world.inverted()
    co = [m @ v.co for v in me.vertices]
    first: dict[tuple, int] = {}
    place = [first.setdefault(tuple(round(c * 5000) for c in p), i) for i, p in enumerate(co)]  # vertices are split at seams
    part, sides = parts_of(me.polygons, place)
    main = max(set(part), key=part.count)
    below = [p for p, g in zip(me.polygons, part) if g == main]
    sheet = {i for p, g in zip(me.polygons, part) if g != main for i in p.vertices}
    ground = BVHTree.FromPolygons(co, [tuple(p.vertices) for p in below])
    normals = [n.vector.copy() for n in me.corner_normals]

    def skin_at(p: Vector) -> tuple[Vector, Vector, float, Vector]:
        """Nearest point of the skin, its face normal, the height of ``p`` above it (negative: below) and the shading normal there."""
        q, normal, face, d = ground.find_nearest(p)
        share = poly_3d_calc([co[v] for v in below[face].vertices], q)
        shade = sum((normals[c] * w for c, w in zip(below[face].loop_indices, share)), Vector())
        return q, normal, d if (p - q).dot(normal) > 0 else -d, shade.normalized()

    open_places = {i for pair, n in sides.items() if n == 1 for i in pair}
    rim = [i for i in sheet if place[i] in open_places and co[i].y <= start]
    flank = sorted((co[i].y, abs(co[i].x)) for i in rim if co[i].y > edge)
    end = {i for i in rim if co[i].y <= edge}
    if len(flank) < 2 or len(end) < 2:
        raise SystemExit(f"[gear] ERROR: lay: {o.name} has no loose sheet with an open edge there")

    def across(p: Vector) -> float:
        return p.x / float(np.interp(p.y, *zip(*flank)))  # -1..1 between the flanks

    places, stood = zip(*sorted((across(co[i]), max(skin_at(co[i])[2], 0.0)) for i in end))
    # Never less towards the flank than nearer the middle: else the side walls stay up as a ridge.
    proud = [max(g for v, g in zip(places, stood) if u * v >= 0 and abs(v) <= abs(u)) for u in places]
    most, turned, foot = 0.0, {}, {}
    for i in sheet:
        p = co[i]
        if p.y >= start:
            continue
        q, normal, gap, shade = skin_at(p)
        t = min((p.y - start) / (edge - start), 1.0)
        s = t * t * (3 - 2 * t)
        if gap > 0:
            left = max(gap - min(float(np.interp(across(p), places, proud)), gap) * s, min(gap, LIFT))
            turned[i] = (gap - left) / gap, shade
            most = max(most, gap - left)
        else:
            left = min(gap * (1 - s), max(gap, -BURY))  # at the same rate, or the line where both cross climbs up the wall
        if abs(gap) > 1e-6:
            me.vertices[i].co = back @ (q + (p - q) * (left / gap))
        if i in end:
            foot[i] = back @ (q - normal * LIP), shade
    for lp in me.loops:
        if lp.vertex_index in turned:
            w, shade = turned[lp.vertex_index]
            normals[lp.index] = normals[lp.index].lerp(shade, w).normalized()

    bm = bmesh.new()
    bm.from_mesh(me)
    uvs = bm.loops.layers.uv.values()
    lip = [e for e in bm.edges if e.is_boundary and all(v.index in end for v in e.verts)]
    paint = {}  # of the upper and lower edge of the lip: from the edge a little way into the sheet
    for e in lip:
        loops = {lp.vert.index: lp for lp in e.link_faces[0].loops}
        third = next(lp for i, lp in loops.items() if i not in {v.index for v in e.verts})
        for v in e.verts:
            here = loops[v.index]
            paint[v.index] = [(here[uv].uv.copy(), here[uv].uv.lerp(third[uv].uv, .05)) for uv in uvs]
    new = bmesh.ops.extrude_edge_only(bm, edges=lip)["geom"]
    bm.verts.index_update()
    parent = {}
    for v in (g for g in new if isinstance(g, bmesh.types.BMVert)):
        parent[v.index] = next(e.other_vert(v).index for e in v.link_edges if e.other_vert(v).index in end)
        v.co = foot[parent[v.index]][0]
    aft = m.to_3x3().transposed() @ Vector((0, -1, 0))
    for f in (g for g in new if isinstance(g, bmesh.types.BMFace)):
        f.normal_update()
        if f.normal.dot(aft) < 0:
            f.normal_flip()
        f.smooth = True
        for lp in f.loops:
            i = lp.vert.index
            for uv, pair in zip(uvs, paint[parent.get(i, i)]):
                lp[uv].uv = pair[i in parent]
    count = len(me.loops)
    bm.to_mesh(me)
    bm.free()
    for lp in me.loops[count:]:  # shaded like the skin, so the lip is no bright line
        normals.append(foot[parent.get(lp.vertex_index, lp.vertex_index)][1])
    me.normals_split_custom_set(normals)
    me.update()
    return f"{len(turned)} vertices, up to {most * 1000:.0f} mm; the edge stood {max(proud) * 1000:.0f} mm above the skin; lip of {len(lip)} faces"


def lay(spec: dict) -> None:
    """``y``: [the edge, where the sheet starts to come down]. Runs after ``[[warp]]``."""
    for r in spec.get("lay", ()):
        o = bpy.data.objects.get(r["object"])
        if o is None:
            raise SystemExit(f"[gear] ERROR: lay: no object {r['object']}")
        print(f"[gear] lay {r.get('name', '')}: {lay_sheet(o, *r['y'])}")
