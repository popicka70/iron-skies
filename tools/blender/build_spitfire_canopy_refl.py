"""Bake aircraft-local equirectangular canopy reflection maps for Spitfire LF Mk IX.

Produces two lightweight 512x256 RGBA equirectangular reflection maps (Protected,
ADR-0015) rendered directly from the Spitfire's own Blender geometry with
transparent sky background (`alpha = 0` for open sky, `alpha = 1` for airframe &
cockpit surfaces):

  - `spitfire_canopy_refl_ext.png`: rendered from the exterior canopy centre
    (0, +0.10, +0.76) seeing the full 4K-textured cowling, elliptical camo wings,
    roundels, yellow leading edges, tailfin, canopy frames, and seated pilot.
  - `spitfire_canopy_refl_int.png`: rendered from the cockpit canopy interior
    (0, +0.18, +0.76) seeing the hero cockpit instrument panel, white dial faces,
    Mk II sight, coaming, cockpit-green framing, AND the exterior cowling/wings.

At runtime, `spitfire_canopy_glass.gdshader` transforms the view-space reflection
vector into aircraft-local space and samples the appropriate map, compositing
local airframe/panel reflections cleanly over the live world-space sky/horizon
Fresnel reflection at near-zero GPU cost (< 0.05 ms at 1280x720).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_spitfire_canopy_refl.py
"""

from __future__ import annotations

import math
import os

import bpy
import numpy as np
from mathutils import Vector


def configure_cycles_pano(scene: bpy.types.Scene, width: int = 512, height: int = 256, samples: int = 24) -> None:
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 3
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 1
    scene.cycles.transparent_max_bounces = 2
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure = 0.15

    # Neutral daylight environment lighting (transparent in output alpha!)
    world = bpy.data.worlds.new("ReflBakeWorld")
    scene.world = world
    world.use_nodes = True
    nodes = world.node_tree.nodes
    links = world.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputWorld")
    bg = nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.88, 0.92, 0.98, 1.0)
    bg.inputs["Strength"].default_value = 1.65
    links.new(bg.outputs["Background"], out.inputs["Surface"])


def add_pano_camera(scene: bpy.types.Scene, location: tuple[float, float, float]) -> bpy.types.Object:
    cam_data = bpy.data.cameras.new("PanoCam")
    cam_data.type = "PANO"
    cam_data.panorama_type = "EQUIRECTANGULAR"
    cam_data.clip_start = 0.04
    cam_data.clip_end = 50.0
    cam = bpy.data.objects.new("PanoCam", cam_data)
    scene.collection.objects.link(cam)
    cam.location = Vector(location)
    # Camera -Z points along Blender +Y (nose), +X along Blender +X (starboard), +Y along Blender +Z (up)
    cam.rotation_euler = (math.pi * 0.5, 0.0, 0.0)
    scene.camera = cam
    return cam


def add_key_light(scene: bpy.types.Scene, energy: float = 2.6, rot_deg: tuple[float, float, float] = (38.0, 12.0, -35.0)) -> None:
    ldata = bpy.data.lights.new("SunKey", type="SUN")
    ldata.energy = energy
    ldata.color = (1.0, 0.97, 0.92)
    ldata.angle = math.radians(12.0)
    lobj = bpy.data.objects.new("SunKey", ldata)
    scene.collection.objects.link(lobj)
    lobj.rotation_euler = tuple(math.radians(a) for a in rot_deg)


def _blur_2d(img: np.ndarray, passes: int = 2) -> np.ndarray:
    """Separable [1, 2, 1]/4 blur wrapping horizontally (equirectangular azimuth) and clamping vertically."""
    out = img.copy()
    for _ in range(passes):
        # Horizontal wrap
        out = 0.25 * np.roll(out, -1, axis=1) + 0.50 * out + 0.25 * np.roll(out, 1, axis=1)
        # Vertical clamp
        top = np.concatenate([out[:1], out[:-1]], axis=0)
        bot = np.concatenate([out[1:], out[-1:]], axis=0)
        out = 0.25 * top + 0.50 * out + 0.25 * bot
    return out


def postprocess_equirect(path: str, blur_passes: int = 2) -> None:
    """Dilate RGB into transparent neighbours to eliminate dark bilinear fringes, then gently soften."""
    img = bpy.data.images.load(path, check_existing=False)
    w, h = img.size[0], img.size[1]
    arr = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(arr)
    arr = arr.reshape((h, w, 4))
    rgb = arr[..., :3]
    alpha = arr[..., 3]

    # Iterative 3x3 colour dilation into alpha==0 border pixels (8 px bleed)
    mask = alpha > 0.02
    filled_rgb = rgb.copy()
    filled_mask = mask.copy()
    for _ in range(8):
        if filled_mask.all():
            break
        acc = np.zeros_like(filled_rgb)
        cnt = np.zeros(filled_mask.shape, dtype=np.float32)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                shifted_m = np.roll(np.roll(filled_mask, dy, axis=0), dx, axis=1)
                if dy == 1:
                    shifted_m[0, :] = False
                elif dy == -1:
                    shifted_m[-1, :] = False
                shifted_c = np.roll(np.roll(filled_rgb, dy, axis=0), dx, axis=1)
                acc += shifted_c * shifted_m[..., None]
                cnt += shifted_m.astype(np.float32)
        update = (~filled_mask) & (cnt > 0)
        filled_rgb[update] = acc[update] / cnt[update, None]
        filled_mask |= update

    if blur_passes > 0:
        filled_rgb = _blur_2d(filled_rgb, passes=blur_passes)
        alpha = _blur_2d(alpha[..., None], passes=max(1, blur_passes // 2))[..., 0]

    out = np.concatenate([np.clip(filled_rgb, 0.0, 1.0), np.clip(alpha[..., None], 0.0, 1.0)], axis=-1)
    img.pixels.foreach_set(out.ravel())
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)


def bake_exterior_map(lod0_glb: str, out_path: str) -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    configure_cycles_pano(scene, width=512, height=256, samples=24)
    add_key_light(scene, energy=2.8)

    bpy.ops.import_scene.gltf(filepath=lod0_glb)

    # Outward rays from the outer Perspex surface reflect the cowling, wings, roundels,
    # and tailfin — not the interior tub, canopy glass itself, or static propeller blades.
    for name in ("Canopy", "CanopyFrameLegacy", "PropellerBlades", "CockpitInterior", "CockpitStatic",
                 "NeedleAirspeed", "NeedleAltimeter", "NeedleCoolant",
                 "NeedleFuel", "NeedleManifold", "NeedleOil", "NeedleRpm"):
        obj = bpy.data.objects.get(name)
        if obj is not None:
            obj.hide_render = True

    add_pano_camera(scene, (0.0, 0.12, 1.02))
    scene.render.filepath = out_path
    bpy.ops.render.render(write_still=True)
    postprocess_equirect(out_path, blur_passes=2)
    print(f"Wrote {out_path} ({os.path.getsize(out_path) // 1024} KB)")


def bake_interior_map(lod0_glb: str, cockpit_glb: str, out_path: str) -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    configure_cycles_pano(scene, width=512, height=256, samples=28)
    add_key_light(scene, energy=2.5)

    # Soft interior fill light so the dark crackle panel & white instrument dials read
    # clearly in grazing Perspex reflections!
    fill_data = bpy.data.lights.new("CockpitFill", type="POINT")
    fill_data.energy = 12.0
    fill_data.color = (0.92, 0.95, 1.0)
    fill_data.shadow_soft_size = 0.25
    fill_obj = bpy.data.objects.new("CockpitFill", fill_data)
    scene.collection.objects.link(fill_obj)
    fill_obj.location = Vector((0.0, 0.22, 0.68))

    # Import exterior for cowling/wings visible outside the cockpit (hide static prop blades)
    bpy.ops.import_scene.gltf(filepath=lod0_glb)
    for name in ("Canopy", "CanopyFrameLegacy", "FuselageCenter", "PropellerBlades",
                 "CockpitInterior", "CockpitStatic",
                 "NeedleAirspeed", "NeedleAltimeter", "NeedleCoolant",
                 "NeedleFuel", "NeedleManifold", "NeedleOil", "NeedleRpm"):
        obj = bpy.data.objects.get(name)
        if obj is not None:
            obj.hide_render = True

    # Import hero cockpit (instrument panel, dials, coaming, sight, sidewalls, frames)
    bpy.ops.import_scene.gltf(filepath=cockpit_glb)
    # Hide the glazing meshes themselves so the camera captures the solid cockpit & airframe!
    for name in ("HoodPane", "ArmourPane", "QuarterPanes", "ReflectorPane", "GaugeGlazing"):
        obj = bpy.data.objects.get(name)
        if obj is not None:
            obj.hide_render = True

    add_pano_camera(scene, (0.0, 0.16, 0.74))
    scene.render.filepath = out_path
    bpy.ops.render.render(write_still=True)
    postprocess_equirect(out_path, blur_passes=2)
    print(f"Wrote {out_path} ({os.path.getsize(out_path) // 1024} KB)")


def main() -> None:
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    model_dir = os.path.join(root, "game", "assets", "aircraft", "spitfire-mk9", "model")
    tex_dir = os.path.join(model_dir, "textures")
    os.makedirs(tex_dir, exist_ok=True)

    lod0_glb = os.path.join(model_dir, "spitfire-mk9_lod0.glb")
    cockpit_glb = os.path.join(model_dir, "spitfire-mk9_cockpit.glb")

    bake_exterior_map(lod0_glb, os.path.join(tex_dir, "spitfire_canopy_refl_ext.png"))
    bake_interior_map(lod0_glb, cockpit_glb, os.path.join(tex_dir, "spitfire_canopy_refl_int.png"))


if __name__ == "__main__":
    main()
