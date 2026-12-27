"""Outer skin that a gear build lost: compares it with a model that is known to be whole, from above and from both sides.

    blender -b --python tools/blender/lost_skin.py -- <whole.glb> <build.glb> <name>

One line per direction with the largest places. A new nacelle (`[[loft]]`), a moved body (`[[shift]]`, `[[warp]]`) and an old part that
was cleaned away show too, so look at each place with `audit_gear.py --view`.
"""

from __future__ import annotations

import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

STEP = .03  # grid of the rays, metres
DEEPER = .06  # the build counts as open where the next surface lies this much further in
SKIP = ("Gear", "Wheel", "Strut")
Cell = tuple[int, int]


def load(path: str) -> tuple[BVHTree, list[tuple[float, float]]]:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=path)
    bpy.context.view_layer.update()
    points: list[Vector] = []
    faces: list[list[int]] = []
    for o in bpy.data.objects:
        if o.type != "MESH" or not o.data.polygons or o.name.startswith(("Prop", "Spinner")) or any(k in o.name for k in SKIP):
            continue
        first = len(points)
        points += [o.matrix_world @ v.co for v in o.data.vertices]
        faces += [[first + i for i in f.vertices] for f in o.data.polygons]
    return BVHTree.FromPolygons(points, faces), [(min(p[i] for p in points), max(p[i] for p in points)) for i in range(3)]


def lost(whole: BVHTree, build: BVHTree, box: list[tuple[float, float]], into: Vector, u: int, v: int) -> dict[Cell, Vector]:
    out: dict[Cell, Vector] = {}
    along = 3 - u - v
    for i in range(int((box[u][1] - box[u][0]) / STEP)):
        for j in range(int((box[v][1] - box[v][0]) / STEP)):
            p = Vector((0, 0, 0))
            p[u], p[v], p[along] = box[u][0] + i * STEP, box[v][0] + j * STEP, -30 * into[along]
            old = whole.ray_cast(p, into)
            if old[0] is None or abs(old[1].dot(into)) < .25:
                continue
            new = build.ray_cast(p, into)[0]
            if new is None or (new - old[0]).dot(into) > DEEPER:
                out[i, j] = old[0]
    return out


def places(cells: dict[Cell, Vector]) -> list[list[Vector]]:
    """Groups of neighbouring cells, largest first; up to three cells are noise at an edge."""
    left, out = dict(cells), []
    while left:
        cell, at = left.popitem()
        todo, group = [cell], [at]
        while todo:
            i, j = todo.pop()
            for m in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                if m in left:
                    group.append(left.pop(m))
                    todo.append(m)
        if len(group) > 3:
            out.append(group)
    return sorted(out, key=len, reverse=True)


def main() -> None:
    before, after, name = sys.argv[sys.argv.index("--") + 1:]
    whole, box = load(before)
    build, _ = load(after)
    for view, into, u, v in (("top", (0, 0, -1), 0, 1), ("right", (-1, 0, 0), 1, 2), ("left", (1, 0, 0), 1, 2)):
        found = places(lost(whole, build, box, Vector(into), u, v))
        text = "; ".join(f"{len(g) * STEP * STEP * 1e4:.0f} cm2 at ({', '.join(f'{sum(q[i] for q in g) / len(g):.2f}' for i in range(3))})" for g in found[:6])
        print(f"[lost] {name} {view}: {len(found)} places {text}")


main()
