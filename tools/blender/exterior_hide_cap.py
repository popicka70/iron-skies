"""Hang exterior parts that stand in a gunner's view under a node the game hides for that gunner.

``ExteriorHideCap_<station>`` serves one station. A part in the way of several stations hangs under
nested ``GunnerHead_<station>`` nodes: the game hides each of them for its own station, and the chain
stays under the old parent, so ``CanopyFrameLegacy`` still hides it in the pilot's view. The outside
view keeps every part. The game culls ``airframe`` back faces, so move skin only where a gunner sees
its outer side (the Ju 88 cabin belly above the nose gunner, who sits in the gondola).

    blender -b --python-exit-code 1 --python tools/blender/exterior_hide_cap.py -- a20g ju88-a4

opens the finished scene, moves the parts named in ``PARTS`` and exports LOD0. Nothing is baked, so
skin, UVs and textures stay as they are. The aircraft builders call ``hang_parts`` themselves.
"""

from __future__ import annotations

import math
import os
import sys
from typing import Callable, NamedTuple

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aircraft_common import export_glb  # noqa: E402
from wave3_builder_lib import export_aircraft_glb  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

Pick = Callable[[Vector, Vector], bool]


class Part(NamedTuple):
    source: str                # mesh to take the faces from
    name: str                  # mesh that receives them
    stations: tuple[str, ...]  # gunners whose view it blocks
    pick: Pick                 # (face centre, normal) in the finished scene: Blender frame, metres


def _collar_lids(y: float, radius: float, z0: float, z1: float) -> Pick:
    """The flat top and bottom of a turret collar; its rim stays."""
    return lambda c, n: math.hypot(c.x, c.y - y) < radius and z0 < c.z < z1 and abs(n.z) > .9


PARTS: dict[str, tuple[Part, ...]] = {
    "tu2": (
        Part("ArmamentDetails", "VentralGunStatic", ("ventral",),
             lambda c, n: abs(c.x) < .16 and -7.40 < c.y < -6.30 and c.z < -.45),
        # Both plugs behind the oval waist windows: the eye is at y -6.1, the hatch between them.
        Part("CabinBulkheads", "VentralBayBulkheads", ("ventral",), lambda c, n: -6.90 < c.y < -6.20),
        Part("ArmamentDetails", "DorsalFwdGunStatic", ("dorsal_fwd",),
             lambda c, n: abs(c.x) < .08 and -.32 < c.y < .60 and c.z > .86),
        Part("ArmamentDetails", "DorsalAftGunStatic", ("dorsal_aft",),
             lambda c, n: abs(c.x) < .08 and -5.45 < c.y < -4.55 and c.z > .54),
        # The three hood bars run on over the open hatch; the station has its own hood.
        Part("ExteriorHardware", "DorsalAftHoodBars", ("dorsal_aft",),
             lambda c, n: abs(c.x) < .29 and -5.04 < c.y < -2.74 and .61 < c.z < .86),
    ),
    "il4": (
        Part("ArmamentDetails", "VentralGunStatic", ("ventral",),
             lambda c, n: abs(c.x) < .17 and -5.10 < c.y < -4.10 and c.z < -.45),
        Part("CabinBulkheads", "VentralBayBulkhead", ("ventral",), lambda c, n: -4.40 < c.y < -4.30),
        Part("ArmamentDetails", "DorsalGunStatic", ("dorsal",),
             lambda c, n: abs(c.x) < .46 and -4.45 < c.y < -3.20 and c.z > 1.12),
    ),
    # The static UBT with its ring, and the pilot's bulkhead against the back of the gunner's head.
    "pe2": (
        Part("ArmamentDetails", "DorsalGunStatic", ("dorsal",),
             lambda c, n: abs(c.x) < .35 and -.05 < c.y < 1.08 and c.z > .96),
        Part("CabinBulkheads", "DorsalBulkhead", ("dorsal",), lambda c, n: .92 < c.y < 1.00),
    ),
    # The gunner's own MG 81Z and its mount; the station model has them too, and those move.
    "ju87d": (
        Part("ExteriorHardware", "RearGunStatic", ("rear",),
             lambda c, n: abs(c.x) < .25 and -3.30 < c.y < -2.35 and .45 < c.z < .95),
    ),
    # The bombardier's deck, just under the nose gunner's eye when the guns point up.
    "b24j": (
        Part("ExtCap_bombardier_cockpit_dark", "NoseTurretDeck", ("nose",),
             lambda c, n: abs(c.x) < .37 and 6.65 < c.y < 7.37 and -.35 < c.z < -.29),
    ),
    # The eye drops below the collar when the guns rise over 40 deg, and the collar is a solid disc.
    "a20g": (Part("ExteriorMetalStrut", "DorsalCollarLids", ("dorsal",), _collar_lids(-2.29, .52, 1.05, 1.15)),),
    "b25j": (Part("ExteriorMetalStrut", "TopCollarLids", ("top",), _collar_lids(.96, .58, 1.36, 1.46)),),
    "b26b": (Part("ExteriorMetalStrut", "TopCollarLids", ("top",), _collar_lids(-5.35, .59, .90, 1.00)),),
    "ju88-a4": (
        Part("ExtCockpitDark", "CabinLiner", ("nose", "dorsal_l", "dorsal_r"), lambda c, n: True),
        Part("ExteriorSkin", "NoseCabinBelly", ("nose",),
             lambda c, n: abs(c.x) < .47 and c.y > 1.95 and .20 < c.z < .47 and n.z < -.6),
        # The station brings its own nose frame; two sets of ribs clutter the sight.
        Part("ExteriorFrame", "NoseGlazingFrame", ("nose",), lambda c, n: c.y > 2.80),
    ),
}
# Existing caps that also hide for a station that has a ``GunnerHead_`` node: (cap, station).
ALSO_HIDDEN_FOR = {"ju88-a4": (("ExteriorHideCap_bombardier", "nose"),)}


def _keep_faces(o: bpy.types.Object, keep: Pick) -> int:
    """Delete the faces that fail ``keep``; returns how many remain.

    The remaining faces keep the normals they had, modifiers included; without that, those next to the
    cut shade differently (7 deg on the Ju 88 belly).
    """
    mesh = o.data
    shaded = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    if len(shaded.loops) != len(mesh.loops):
        raise RuntimeError(f"{o.name}: a modifier changes the topology")
    normals = [x for corner in shaded.corner_normals for x in corner.vector]
    mesh.attributes.new("hang_normal", "FLOAT_VECTOR", "CORNER").data.foreach_set("vector", normals)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    mw = o.matrix_world
    turn = mw.to_3x3().inverted().transposed()
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if not keep(mw @ f.calc_center_median(), (turn @ f.normal).normalized())],
                     context="FACES")
    bm.to_mesh(mesh)
    count = len(bm.faces)
    bm.free()
    stored = mesh.attributes["hang_normal"]
    normals = [0.0] * (3 * len(mesh.loops))
    stored.data.foreach_get("vector", normals)
    mesh.attributes.remove(stored)
    mesh.normals_split_custom_set([normals[i:i + 3] for i in range(0, len(normals), 3)])
    mesh.update()
    return count


def _parent_keep(o: bpy.types.Object, parent: bpy.types.Object | None) -> None:
    world = o.matrix_world.copy()
    o.parent = parent
    o.matrix_parent_inverse = Matrix.Identity(4)
    o.matrix_world = world
    bpy.context.view_layer.update()


def _empty(name: str, like: bpy.types.Object, parent: bpy.types.Object | None) -> bpy.types.Object:
    if name in bpy.data.objects:
        raise RuntimeError(f"{name} exists already")
    node = bpy.data.objects.new(name, None)
    like.users_collection[0].objects.link(node)
    bpy.context.view_layer.update()
    _parent_keep(node, parent)
    return node


def _hidden_for(stations: tuple[str, ...], src: bpy.types.Object) -> bpy.types.Object:
    """The node to hang a part under so that it vanishes for each of ``stations``.

    A part that hides for another station already stays under that cap.
    """
    if len(stations) == 1 and src.parent is None:
        name = f"ExteriorHideCap_{stations[0]}"
        return bpy.data.objects.get(name) or _empty(name, src, None)
    node = src.parent
    for sid in stations:
        node = _empty(f"GunnerHead_{sid}", src, node)
    return node


def hang_parts(aircraft: str, *, only_new: bool = False) -> None:
    """``only_new``: skip what a saved ``.blend`` has already; a builder starts from none."""
    bpy.context.view_layer.update()
    for source, name, stations, pick in PARTS[aircraft]:
        if only_new and name in bpy.data.objects:
            continue
        if name in bpy.data.objects:
            raise RuntimeError(f"{aircraft}: {name} exists already")
        src = bpy.data.objects[source]
        world, before = src.matrix_world.copy(), len(src.data.polygons)
        part = src.copy()
        part.data = src.data.copy()
        part.name = part.data.name = name
        src.users_collection[0].objects.link(part)
        part.matrix_world = world
        _parent_keep(part, _hidden_for(stations, src))
        moved = _keep_faces(part, pick)
        left = _keep_faces(src, lambda c, n: not pick(c, n))
        if not moved or moved + left != before:
            raise RuntimeError(f"{aircraft} {source}: {before} faces became {moved} + {left}")
        if not left:
            bpy.data.objects.remove(src, do_unlink=True)
        print(f"[{aircraft}] {moved} of {before} faces {source} -> {name}, hidden for {', '.join(stations)}")
    for cap_name, sid in ALSO_HIDDEN_FOR.get(aircraft, ()):
        _parent_keep(bpy.data.objects[cap_name], bpy.data.objects[f"GunnerHead_{sid}"])


def main() -> None:
    ids = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if not ids or any(a not in PARTS for a in ids):
        raise SystemExit(f"usage: -- <aircraft ...>, one or more of {', '.join(PARTS)}")
    for aircraft in ids:
        bpy.ops.wm.open_mainfile(filepath=os.path.join(ROOT, f"art/aircraft/{aircraft}/{aircraft}.blend"))
        hang_parts(aircraft, only_new=True)
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_mainfile()
        glb = os.path.join(ROOT, f"game/assets/aircraft/{aircraft}/model/{aircraft}_lod0.glb")
        # The exporter that the aircraft's own builder uses.
        if aircraft in ("tu2", "il4", "pe2"):
            export_aircraft_glb(glb)
        else:
            names = ("Exterior", "Cockpit") if aircraft == "ju87d" else ("EXTERIOR",)
            export_glb(glb, [o for n in names for o in bpy.data.collections[n].all_objects])


if __name__ == "__main__":
    main()
