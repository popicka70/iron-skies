"""Hang exterior parts that stand in a gunner's view under ``ExteriorHideCap_<station>``.

The game hides that node while the player sits in the station, so the outside view keeps the parts.
Skin is never moved: the game culls ``airframe`` back faces, so it does not block the view.

    blender -b --python-exit-code 1 --python tools/blender/exterior_hide_cap.py -- tu2 il4

opens the finished scene, moves the parts named in ``VENTRAL_PARTS`` and exports LOD0. Nothing is
baked, so skin, UVs and textures stay as they are. ``build_tu2.py`` and ``build_il4.py`` call
``hang_ventral_parts`` themselves.
"""

from __future__ import annotations

import os
import sys
from typing import Callable

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wave3_builder_lib import export_aircraft_glb  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

# (source mesh, name of the moved part, which face centres to move; Blender frame, metres)
Part = tuple[str, str, Callable[[Vector], bool]]
VENTRAL_PARTS: dict[str, tuple[Part, ...]] = {
    "tu2": (
        ("ArmamentDetails", "VentralGunStatic", lambda c: abs(c.x) < .16 and -7.40 < c.y < -6.30 and c.z < -.45),
        # Both plugs behind the oval waist windows: the eye is at y -6.1, the hatch between them.
        ("CabinBulkheads", "VentralBayBulkheads", lambda c: -6.90 < c.y < -6.20),
    ),
    "il4": (
        ("ArmamentDetails", "VentralGunStatic", lambda c: abs(c.x) < .17 and -5.10 < c.y < -4.10 and c.z < -.45),
        ("CabinBulkheads", "VentralBayBulkhead", lambda c: -4.40 < c.y < -4.30),
    ),
}


def _keep_faces(o: bpy.types.Object, keep: Callable[[Vector], bool]) -> int:
    """Delete the faces whose world centre fails ``keep``; returns how many remain."""
    bm = bmesh.new()
    bm.from_mesh(o.data)
    mw = o.matrix_world
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if not keep(mw @ f.calc_center_median())], context="FACES")
    bm.to_mesh(o.data)
    count = len(bm.faces)
    bm.free()
    o.data.update()
    return count


def hang_ventral_parts(aircraft: str) -> None:
    cap_name = "ExteriorHideCap_ventral"
    if cap_name in bpy.data.objects:
        raise RuntimeError(f"{aircraft}: {cap_name} exists already")
    bpy.context.view_layer.update()
    cap = bpy.data.objects.new(cap_name, None)
    bpy.data.objects["CabinBulkheads"].users_collection[0].objects.link(cap)
    for source, name, pred in VENTRAL_PARTS[aircraft]:
        src = bpy.data.objects[source]
        world, before = src.matrix_world.copy(), len(src.data.polygons)
        part = src.copy()
        part.data = src.data.copy()
        part.name = part.data.name = name
        src.users_collection[0].objects.link(part)
        part.parent = cap
        part.matrix_parent_inverse = Matrix.Identity(4)
        part.matrix_world = world
        bpy.context.view_layer.update()
        moved = _keep_faces(part, pred)
        left = _keep_faces(src, lambda c: not pred(c))
        if not moved or moved + left != before:
            raise RuntimeError(f"{aircraft} {source}: {before} faces became {moved} + {left}")
        print(f"[{aircraft}] {moved} of {before} faces {source} -> {name}")
    bpy.context.view_layer.update()


def main() -> None:
    ids = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if not ids or any(a not in VENTRAL_PARTS for a in ids):
        raise SystemExit(f"usage: -- <aircraft ...>, one or more of {', '.join(VENTRAL_PARTS)}")
    for aircraft in ids:
        bpy.ops.wm.open_mainfile(filepath=os.path.join(ROOT, f"art/aircraft/{aircraft}/{aircraft}.blend"))
        hang_ventral_parts(aircraft)
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_mainfile()
        export_aircraft_glb(os.path.join(ROOT, f"game/assets/aircraft/{aircraft}/model/{aircraft}_lod0.glb"))


if __name__ == "__main__":
    main()
