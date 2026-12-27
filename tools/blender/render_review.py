"""Bright review pictures of an exterior GLB, with back faces culled as the game does.

The gallery shows the model in the game's light from 20 m, too dark and small to judge a shape. This uses
Workbench (flat studio light, textures on), so one aircraft takes seconds: port, top, bottom, front, rear and four
three-quarter views, orthographic for the first five. Gear stays down unless --gear-up.

    blender --background --python tools/blender/render_review.py -- --out <dir> --aircraft tu2 il4 [--glb file.glb]
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
# name: (azimuth from the tail, elevation, orthographic)
VIEWS = {"port": (270, 0, True), "top": (0, 90, True), "bottom": (0, -90, True), "front": (180, 0, True),
         "rear": (0, 0, True), "fq_high": (215, 25, False), "rq_high": (325, 25, False),
         "fq_low": (145, -15, False), "rq_low": (35, -15, False)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--aircraft", nargs="+", required=True)
    parser.add_argument("--glb")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--views", nargs="+", default=list(VIEWS))
    parser.add_argument("--width", type=int, default=1200)
    parser.add_argument("--gear-up", action="store_true")
    parser.add_argument("--aim", type=float, nargs=3, help="look at this point (Blender metres: +Y nose, +Z up)")
    parser.add_argument("--size", type=float, help="picture width in metres (with --aim)")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    args.out.mkdir(parents=True, exist_ok=True)
    for aircraft in args.aircraft:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        glb = args.glb or ROOT / f"game/assets/aircraft/{aircraft}/model/{aircraft}_lod0.glb"
        bpy.ops.import_scene.gltf(filepath=str(glb))
        scene = bpy.context.scene
        shown = []
        for obj in scene.objects:
            if obj.type != "MESH":
                continue
            chain, node = [obj.name], obj
            while node.parent:
                node = node.parent
                chain.append(node.name)
            hide = any("Needle" in n or "Fallback" in n for n in chain)
            hide |= args.gear_up and any(n.startswith("Gear") and "Bay" not in n and "Door" not in n for n in chain)
            obj.hide_render = hide
            if not hide:
                shown += [obj.matrix_world @ Vector(c) for c in obj.bound_box]
            for slot in obj.material_slots:
                if slot.material:
                    slot.material.use_backface_culling = "airframe" in slot.material.name.lower()
        lo = Vector(min(p[i] for p in shown) for i in range(3))
        hi = Vector(max(p[i] for p in shown) for i in range(3))
        centre = Vector(args.aim) if args.aim else (lo + hi) / 2
        size = hi - lo
        scene.render.engine = "BLENDER_WORKBENCH"
        shading = scene.display.shading
        shading.light = "STUDIO"
        shading.color_type = "TEXTURE"
        shading.show_backface_culling = True
        shading.show_cavity = True
        shading.cavity_type = "WORLD"
        scene.display.render_aa = "8"
        scene.view_settings.view_transform = "Standard"
        scene.view_settings.gamma = 2.0  # the paint is dark; shape matters here, not colour
        world = bpy.data.worlds.new("ReviewSky")
        world.color = (0.40, 0.45, 0.50)
        scene.world = world
        scene.render.image_settings.file_format = "JPEG"
        scene.render.image_settings.quality = 90
        camera = bpy.data.objects.new("ReviewCamera", bpy.data.cameras.new("ReviewCamera"))
        scene.collection.objects.link(camera)
        scene.camera = camera
        camera.data.clip_end = 500
        for view in args.views:
            azimuth, elevation, ortho = VIEWS[view]
            a, e = math.radians(azimuth), math.radians(elevation)
            direction = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
            if view in ("top", "bottom"):
                wide, high = size.x, size.y
            elif view == "port":
                wide, high = size.y, size.z
            else:
                wide, high = size.x, size.z if ortho else size.x * 0.6
            wide, high = (args.size, args.size * 0.65) if args.size else (wide * 1.04, high * 1.08)
            scene.render.resolution_x = args.width
            scene.render.resolution_y = max(int(args.width * high / wide), 200)
            camera.data.type = "ORTHO" if ortho else "PERSP"
            camera.data.ortho_scale = max(wide, high)
            camera.data.lens = 70
            distance = 100 if ortho else max(wide, size.y if not args.size else 0) * 1.95
            camera.location = centre + direction * distance
            if view in ("top", "bottom"):
                # Nose up the page in both.
                camera.rotation_euler = (0, 0, 0) if view == "top" else (0, math.pi, 0)
            else:
                camera.rotation_euler = (-direction).to_track_quat("-Z", "Y").to_euler()
            scene.render.filepath = str(args.out / f"{aircraft}_{view}.jpg")
            bpy.ops.render.render(write_still=True)


main()
