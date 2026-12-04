"""Measure the cockpit glazing/frame fit against the exterior canopy surface.

The D-9/K-4 cockpit gate: every cockpit frame or pane edge that meets the
exterior glazing must sit within 1 cm of the LOD0 hood surface, and no part may
have a gap larger than 5 mm to its mount. The measurement uses a BVH against the
exterior canopy *surface* (lesson 52); a vertex KD-tree reads centimetres
because the exterior mesh is coarse.

Usage (Blender, after the exterior and cockpit GLBs exist):

    blender --background --threads 6 --python tools/blender/check_cockpit_fit.py -- \
        --exterior game/assets/aircraft/bf109-k4/model/bf109-k4_lod0.glb \
        --cockpit game/assets/aircraft/bf109-k4/model/bf109-k4_cockpit.glb \
        --aircraft bf109-k4
"""

import argparse
import sys

import bpy
from mathutils.bvhtree import BVHTree


def reset() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def import_glb(path: str) -> None:
    bpy.ops.import_scene.gltf(filepath=path)


def object_bvh(name: str) -> BVHTree:
    obj = bpy.data.objects.get(name)
    if obj is None:
        raise SystemExit(f"missing object {name!r}")
    mesh = obj.data
    mesh.calc_loop_triangles()
    vertices = [obj.matrix_world @ vertex.co for vertex in mesh.vertices]
    polygons = [tuple(triangle.vertices) for triangle in mesh.loop_triangles]
    return BVHTree.FromPolygons(vertices, polygons)


def distances(obj_name: str, tree: BVHTree) -> list[float]:
    obj = bpy.data.objects.get(obj_name)
    if obj is None:
        raise SystemExit(f"missing object {obj_name!r}")
    return [tree.find_nearest(obj.matrix_world @ vertex.co)[3]
            for vertex in obj.data.vertices]


def main() -> None:
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aircraft", required=True)
    parser.add_argument("--exterior", required=True)
    parser.add_argument("--cockpit", required=True)
    parser.add_argument("--max-mm", type=float, default=10.0)
    parser.add_argument("--gap-mm", type=float, default=5.0)
    options = parser.parse_args(args)

    reset()
    import_glb(options.exterior)
    hood = object_bvh("Canopy")
    import_glb(options.cockpit)

    print(f"{options.aircraft}: cockpit frame gate against {options.exterior}")
    worst = 0.0
    for name in ("HoodPane", "ArmourPane"):
        values = distances(name, hood)
        if not values:
            print(f"  {name:16s} no vertices")
            continue
        high = max(values) * 1000.0
        low = min(values) * 1000.0
        worst = max(worst, high)
        print(f"  {name:16s} {len(values):5d} verts  "
              f"min {low:5.2f} mm  mean {sum(values)/len(values)*1000:5.2f} mm  "
              f"max {high:5.2f} mm")
    # The rear armour pane is internal by design (inboard of the rear frame, not
    # a glazing edge); report it but do not gate it against the hood surface.
    values = distances("RearArmourPane", hood)
    if values:
        print(f"  RearArmourPane   {len(values):5d} verts  "
              f"min {min(values)*1000:5.2f} mm  max {max(values)*1000:5.2f} mm "
              f"(internal, not a glazing edge)")

    # The two windscreen panes share the forward bow: the gap between them is
    # the mount gap. The rear armour pane is internal by design (it is not a
    # glazing edge) and is reported but not gated.
    armour = object_bvh("ArmourPane")
    hood_gap = min(distances("HoodPane", armour))
    armour_gap = min(distances("ArmourPane", object_bvh("HoodPane")))
    gap = max(hood_gap, armour_gap) * 1000.0
    print(f"  windscreen pane mount gap {gap:5.2f} mm "
          f"(HoodPane->ArmourPane, ArmourPane->HoodPane)")

    ok = worst <= options.max_mm and gap <= options.gap_mm
    print(f"  max surface distance {worst:.2f} mm (<= {options.max_mm:.1f}), "
          f"mount gap {gap:.2f} mm (<= {options.gap_mm:.1f}): "
          f"{'PASS' if ok else 'FAIL'}")
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
