#!/usr/bin/env python3
"""Offline Blender 4.5 Mantaflow + Cycles baker for Spec 0088 explosion atlases.

Copyright (c) 2026 Pavel Opicka (GitHub: popicka70). All rights reserved.
Licence: LICENSE-ASSETS.md in the repository root (ADR-0015 — generator of a
specific protected asset; see tools/textures/LICENSE).

Generates 7 physically grounded, tile-aligned, non-clipping RGBA8 PNG atlases
under ``game/assets/vfx/explosions/`` (100% original procedural + Mantaflow
simulations; zero third-party VDBs or imagery):
  1. fireball_billow_8x8.png      (2048x2048, linear)  R=soot, G=heat, B=edge/ember, A=density
  2. fireball_flow_8x8.png        (1024x1024, linear)  RG=2D flow (0.035 cell UV), B=vortex, A=1
  3. plume_6way_pos_8x8.png       (1024x1024, linear)  R=+X, G=+Y, B=+Z, A=AO (1=exposed)
  4. plume_6way_neg_8x8.png       (1024x1024, linear)  R=-X, G=-Y, B=-Z, A=core scatter
  5. water_spire_8x8.png          (1024x1024, linear)  R=foam/spray, G=jet streaks, B=curtain, A=alpha
  6. crater_pom_albedo.png        (1024x1024, sRGB)    RGB=neutral pit/berm/ejecta, A=radial mask
  7. crater_pom_height_normal.png (1024x1024, linear)  RG=normal XY (-dH/du,-dH/dv), B=height, A=ember
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile
import time
from typing import Sequence

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT_DIR = REPO_ROOT / "game" / "assets" / "vfx" / "explosions"
COLAB_CONFIG_PATH = Path.home() / ".cache" / "iron-skies" / "colab" / "sessions" / "0088-atlases.json"
BLENDER_VERSION = "4.5.17"
BLENDER_URL = f"https://download.blender.org/release/Blender4.5/blender-{BLENDER_VERSION}-linux-x64.tar.xz"
GENERIC_UA = "IronSkies-reference-fetch/1.0 (open-source flight sim; contact via repo)"
GRID = 8
NUM_FRAMES = GRID * GRID
FLOW_SCALE_UV = 0.035

EXPECTED_ATLASES = {
    "fireball_billow_8x8.png": (2048, 2048),
    "fireball_flow_8x8.png": (1024, 1024),
    "plume_6way_pos_8x8.png": (1024, 1024),
    "plume_6way_neg_8x8.png": (1024, 1024),
    "water_spire_8x8.png": (1024, 1024),
    "crater_pom_albedo.png": (1024, 1024),
    "crater_pom_height_normal.png": (1024, 1024),
}

LICENSE_TEXT = """Explosion VFX texture atlases (spec 0088 / ADR-0042)
====================================================

The offline-baked explosion flipbooks, 6-way directional lightmaps, water spire
atlas, and bomb crater POM textures in this directory (fireball_billow_8x8.png,
fireball_flow_8x8.png, plume_6way_pos_8x8.png, plume_6way_neg_8x8.png,
water_spire_8x8.png, crater_pom_albedo.png, crater_pom_height_normal.png) were
generated from 100% original procedural and Blender Mantaflow/Cycles simulations
by tools/textures/gen_explosion_atlases.py.

Copyright (c) 2026 Pavel Opicka (GitHub: popicka70). All rights reserved.
Licence: LICENSE-ASSETS.md in the repository root (ADR-0015).
"""


# ---------------------------------------------------------------------------
# Pure-NumPy image, filtering, optical-flow & packing helpers
# ---------------------------------------------------------------------------

def _clamp01(x: np.ndarray) -> np.ndarray: return np.clip(x, 0.0, 1.0)


def _smoothstep(edge0, edge1, x: np.ndarray) -> np.ndarray:
    denom = np.where(edge1 >= edge0, np.maximum(edge1 - edge0, 1e-6), np.minimum(edge1 - edge0, -1e-6))
    t = np.clip((x - edge0) / denom, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _gaussian_blur2d(img: np.ndarray, sigma: float) -> np.ndarray:
    if sigma <= 0.1: return img.astype(np.float32, copy=True)
    rad = max(1, int(math.ceil(3.0 * sigma)))
    k = np.exp(-0.5 * (np.arange(-rad, rad + 1, dtype=np.float32) / sigma) ** 2); k /= k.sum()
    pad_x = np.pad(img.astype(np.float32), ((0, 0), (rad, rad)), mode="edge")
    tmp = sum(w * pad_x[:, i : i + img.shape[1]] for i, w in enumerate(k))
    pad_y = np.pad(tmp, ((rad, rad), (0, 0)), mode="edge")
    return sum(w * pad_y[i : i + img.shape[0], :] for i, w in enumerate(k))


def _box_downsample2x(arr: np.ndarray) -> np.ndarray:
    h2, w2 = arr.shape[0] // 2, arr.shape[1] // 2
    s = (h2, 2, w2, 2) if arr.ndim == 2 else (h2, 2, w2, 2, arr.shape[2])
    return arr[: h2 * 2, : w2 * 2].reshape(s).mean(axis=(1, 3))


def _bilinear_sample(img: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    xc, yc = np.clip(x, 0.0, w - 1.001), np.clip(y, 0.0, h - 1.001)
    x0, y0 = np.floor(xc).astype(np.int32), np.floor(yc).astype(np.int32)
    x1, y1 = np.minimum(x0 + 1, w - 1), np.minimum(y0 + 1, h - 1)
    fx, fy = (xc - x0, yc - y0) if img.ndim == 2 else ((xc - x0)[..., None], (yc - y0)[..., None])
    return (img[y0, x0] * (1 - fx) + img[y0, x1] * fx) * (1 - fy) + (img[y1, x0] * (1 - fx) + img[y1, x1] * fx) * fy


def _dilate_by_alpha(field: np.ndarray, alpha: np.ndarray, iters: int = 8) -> np.ndarray:
    out = field.astype(np.float32, copy=True)
    mask = alpha > 0.03
    for _ in range(iters):
        if np.all(mask):
            break
        num, den = np.zeros_like(out), np.zeros(alpha.shape, dtype=np.float32)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, 1), (-1, 1), (1, -1)):
            sm = np.roll(np.roll(mask, dy, axis=0), dx, axis=1)
            sv = np.roll(np.roll(out, dy, axis=0), dx, axis=1)
            if dy == 1: sm[0, :] = False
            elif dy == -1: sm[-1, :] = False
            if dx == 1: sm[:, 0] = False
            elif dx == -1: sm[:, -1] = False
            mw = sm.astype(np.float32) * (1.0 if (dy == 0 or dx == 0) else 0.5)
            num += sv * (mw[..., None] if out.ndim == 3 else mw)
            den += mw
        fill = (~mask) & (den > 1e-4)
        if not np.any(fill):
            break
        out[fill] = num[fill] / (den[fill, None] if out.ndim == 3 else den[fill])
        mask |= fill
    return out


def _edge_margin_mask(h: int, w: int, margin_frac: float = 0.055) -> np.ndarray:
    y = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    return _smoothstep(margin_frac * 0.28, margin_frac, np.minimum(np.minimum(x, 1.0 - x), np.minimum(y, 1.0 - y)))


def _compute_optical_flow_pair(img0: np.ndarray, img1: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    try:
        import cv2  # type: ignore

        g0 = np.clip(img0 * 255.0, 0.0, 255.0).astype(np.uint8)
        g1 = np.clip(img1 * 255.0, 0.0, 255.0).astype(np.uint8)
        flow = cv2.calcOpticalFlowFarneback(g0, g1, None, 0.5, 4, 15, 5, 7, 1.5, 0)
        return flow[..., 0].astype(np.float32), flow[..., 1].astype(np.float32)
    except Exception:
        pass

    pyr0, pyr1 = [img0.astype(np.float32)], [img1.astype(np.float32)]
    for _ in range(3):
        pyr0.append(_box_downsample2x(_gaussian_blur2d(pyr0[-1], 1.0)))
        pyr1.append(_box_downsample2x(_gaussian_blur2d(pyr1[-1], 1.0)))
    vx = np.zeros_like(pyr0[-1])
    vy = np.zeros_like(pyr0[-1])
    for lvl in range(len(pyr0) - 1, -1, -1):
        a, b = pyr0[lvl], pyr1[lvl]
        hl, wl = a.shape
        if vx.shape != (hl, wl):
            yy, xx = np.meshgrid(np.linspace(0, vx.shape[0] - 1, hl, dtype=np.float32),
                                 np.linspace(0, vx.shape[1] - 1, wl, dtype=np.float32), indexing="ij")
            vx, vy = _bilinear_sample(vx, xx, yy) * 2.0, _bilinear_sample(vy, xx, yy) * 2.0
        yy, xx = np.meshgrid(np.arange(hl, dtype=np.float32), np.arange(wl, dtype=np.float32), indexing="ij")
        for _ in range(4):
            bw = _bilinear_sample(b, xx + vx, yy + vy)
            ix = 0.5 * (np.gradient(a, axis=1) + np.gradient(bw, axis=1))
            iy = 0.5 * (np.gradient(a, axis=0) + np.gradient(bw, axis=0))
            it = bw - a
            sxx, syy = _gaussian_blur2d(ix * ix, 3.0) + 0.004, _gaussian_blur2d(iy * iy, 3.0) + 0.004
            sxy, sxt, syt = _gaussian_blur2d(ix * iy, 3.0), _gaussian_blur2d(ix * it, 3.0), _gaussian_blur2d(iy * it, 3.0)
            det = sxx * syy - sxy * sxy + 1e-6
            vx = _gaussian_blur2d(vx + np.clip(-(syy * sxt - sxy * syt) / det, -3.5, 3.5), 1.5)
            vy = _gaussian_blur2d(vy + np.clip(-(sxx * syt - sxy * sxt) / det, -3.5, 3.5), 1.5)
    return vx, vy


def _save_rgba_png(arr_f32: np.ndarray, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    u8 = np.clip(np.rint(arr_f32 * 255.0), 0, 255).astype(np.uint8)
    try:
        from PIL import Image

        Image.fromarray(u8, mode="RGBA").save(path, format="PNG", optimize=True, compress_level=9)
        return
    except ImportError:
        pass

    # Save via Blender when Pillow is absent
    import bpy  # type: ignore
    h, w = u8.shape[:2]
    img = bpy.data.images.new(name=path.stem, width=w, height=h, alpha=True, float_buffer=False)
    img.colorspace_settings.name = "Non-Color"
    img.pixels.foreach_set((u8[::-1].astype(np.float32) / 255.0).ravel())
    sc = bpy.context.scene
    old_vt = sc.view_settings.view_transform
    sc.view_settings.view_transform = "Raw"
    sc.render.image_settings.file_format, sc.render.image_settings.color_mode, sc.render.image_settings.color_depth, sc.render.image_settings.compression = "PNG", "RGBA", "8", 100
    img.save_render(str(path), scene=sc)
    sc.view_settings.view_transform = old_vt
    bpy.data.images.remove(img)


def _pack_atlas(frames: Sequence[np.ndarray], grid: int = GRID) -> np.ndarray:
    ch, cw, cc = frames[0].shape
    atlas = np.zeros((grid * ch, grid * cw, cc), dtype=np.float32)
    for idx, f in enumerate(frames):
        r, c = divmod(idx, grid)
        atlas[r * ch : (r + 1) * ch, c * cw : (c + 1) * cw, :] = f
    return atlas


def _unpack_atlas(atlas: np.ndarray, grid: int = GRID) -> list[np.ndarray]:
    ch, cw = atlas.shape[0] // grid, atlas.shape[1] // grid
    return [atlas[r * ch : (r + 1) * ch, c * cw : (c + 1) * cw, :] for r in range(grid) for c in range(grid)]


def build_flow_frames(guide_frames: Sequence[np.ndarray], alpha_frames: Sequence[np.ndarray]) -> list[np.ndarray]:
    """Build 64 optical-flow frames (RG=cell-local UV delta/0.035, B=toroidal vortex, A=1)."""
    cell = guide_frames[0].shape[0]
    yy_n, xx_n = np.meshgrid(np.linspace(-1, 1, cell, dtype=np.float32), np.linspace(-1, 1, cell, dtype=np.float32), indexing="ij")
    out: list[np.ndarray] = []
    prev_vx = np.zeros((cell, cell), dtype=np.float32)
    prev_vy = np.zeros((cell, cell), dtype=np.float32)
    for idx in range(len(guide_frames)):
        if idx < len(guide_frames) - 1:
            vx_px, vy_px = _compute_optical_flow_pair(guide_frames[idx], guide_frames[idx + 1])
            vx_px, vy_px = _gaussian_blur2d(vx_px, 1.5), _gaussian_blur2d(vy_px, 1.5)
            prev_vx, prev_vy = vx_px, vy_px
        else:
            vx_px, vy_px = prev_vx * 0.85, prev_vy * 0.85

        a = alpha_frames[idx]
        vx_dil = _dilate_by_alpha(vx_px / float(cell), a, iters=10)
        vy_dil = _dilate_by_alpha(vy_px / float(cell), a, iters=10)
        far_mask = _clamp01(_gaussian_blur2d((a > 0.02).astype(np.float32), 6.0) * 2.2)
        vx_norm = np.clip((vx_dil * far_mask) / FLOW_SCALE_UV, -1.0, 1.0)
        vy_norm = np.clip((vy_dil * far_mask) / FLOW_SCALE_UV, -1.0, 1.0)

        curl = np.abs(np.gradient(vy_dil, axis=1) - np.gradient(vx_dil, axis=0))
        c95 = float(np.percentile(curl[a > 0.08], 95.0)) if np.any(a > 0.08) else 0.01
        rad = np.hypot(xx_n, yy_n + 0.12)
        torus = np.exp(-((rad - 0.52) / 0.24) ** 2) * _smoothstep(-0.35, 0.35, -yy_n)
        vortex = _clamp01((0.65 * _clamp01(curl / max(c95, 1e-4)) + 0.35 * torus) * _smoothstep(0.02, 0.20, a))
        out.append(np.stack([0.5 + 0.5 * vx_norm, 0.5 + 0.5 * vy_norm, vortex, np.ones_like(vortex)], axis=-1))
    return out


# ---------------------------------------------------------------------------
# Blender 4.5 Mantaflow + Cycles scene helpers & bakers
# ---------------------------------------------------------------------------

def _configure_cycles(scene, device_pref: str = "OPTIX") -> str:
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    if device_pref != "CPU":
        for backend in (("OPTIX", "CUDA") if device_pref == "OPTIX" else (device_pref,)):
            try:
                prefs.compute_device_type = backend
                prefs.get_devices()
                if any((setattr(d, "use", str(getattr(d, "type", "")).upper() == backend) or d.use) for d in prefs.devices):
                    scene.cycles.device = "GPU"
                    print(f"[atlas-baker] Cycles device: {backend}", flush=True)
                    return backend
            except Exception:
                continue
    scene.cycles.device = "CPU"
    print("[atlas-baker] Cycles device: CPU", flush=True)
    return "CPU"


def _reset_scene(res_x: int, res_y: int, samples: int, device_pref: str) -> tuple[object, str]:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    backend = _configure_cycles(scene, device_pref)
    scene.cycles.samples, scene.cycles.use_adaptive_sampling, scene.cycles.adaptive_threshold = samples, True, 0.04
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPTIX" if backend == "OPTIX" else "OPENIMAGEDENOISE"
    scene.cycles.volume_bounces, scene.cycles.volume_step_rate, scene.cycles.volume_max_steps = 1, 1.25, 256
    scene.cycles.max_bounces, scene.cycles.diffuse_bounces, scene.cycles.glossy_bounces, scene.cycles.transparent_max_bounces = 4, 2, 1, 16
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage, scene.render.film_transparent = res_x, res_y, 100, True
    scene.view_settings.view_transform, scene.view_settings.look, scene.view_settings.exposure, scene.view_settings.gamma = "Raw", "None", 0.0, 1.0
    scene.render.image_settings.file_format, scene.render.image_settings.color_mode, scene.render.image_settings.color_depth = "OPEN_EXR", "RGBA", "32"
    world = bpy.data.worlds.new("BakeWorld")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value, bg.inputs["Strength"].default_value = (0.0, 0.0, 0.0, 1.0), 0.0
    scene.world = world
    return scene, backend


def _render_exr_topdown(scene, exr_path: Path) -> np.ndarray:
    scene.render.filepath = str(exr_path)
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(str(exr_path), check_existing=False)
    w, h = img.size[0], img.size[1]
    buf = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(buf)
    bpy.data.images.remove(img)
    return buf.reshape(h, w, 4)[::-1].copy()


def _add_sun(name: str, from_dir: tuple[float, float, float], color: tuple[float, float, float], energy: float):
    from mathutils import Vector

    ld = bpy.data.lights.new(name=name, type="SUN")
    ld.energy, ld.color, ld.angle = energy, color, math.radians(14.0)
    obj = bpy.data.objects.new(name=name, object_data=ld)
    bpy.context.collection.objects.link(obj)
    obj.rotation_euler = Vector((-from_dir[0], -from_dir[1], -from_dir[2])).normalized().to_track_quat("-Z", "Y").to_euler()
    return obj


def _make_vol_scatter_mat(name: str, density_mult: float = 11.5, anisotropy: float = 0.28):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    ad = nt.nodes.new("ShaderNodeAttribute"); ad.attribute_name = "density"
    af = nt.nodes.new("ShaderNodeAttribute"); af.attribute_name = "flame"
    mf = nt.nodes.new("ShaderNodeMath"); mf.operation = "MULTIPLY"; mf.inputs[1].default_value = 0.55
    add = nt.nodes.new("ShaderNodeMath"); add.operation = "ADD"
    md = nt.nodes.new("ShaderNodeMath"); md.operation = "MULTIPLY"; md.inputs[1].default_value = density_mult
    vp = nt.nodes.new("ShaderNodeVolumePrincipled")
    vp.inputs["Color"].default_value = (0.94, 0.94, 0.94, 1.0)
    vp.inputs["Anisotropy"].default_value = anisotropy
    vp.inputs["Emission Strength"].default_value = 0.0
    vp.inputs["Blackbody Intensity"].default_value = 0.0
    vp.inputs["Density Attribute"].default_value = ""
    nt.links.new(af.outputs["Fac"], mf.inputs[0])
    nt.links.new(ad.outputs["Fac"], add.inputs[0]); nt.links.new(mf.outputs["Value"], add.inputs[1])
    nt.links.new(add.outputs["Value"], md.inputs[0]); nt.links.new(md.outputs["Value"], vp.inputs["Density"])
    nt.links.new(vp.outputs["Volume"], out.inputs["Volume"])
    return mat


def _make_fireball_data_mat(name: str, density_mult: float = 11.5):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    ad = nt.nodes.new("ShaderNodeAttribute"); ad.attribute_name = "density"
    af = nt.nodes.new("ShaderNodeAttribute"); af.attribute_name = "flame"
    at = nt.nodes.new("ShaderNodeAttribute"); at.attribute_name = "temperature"

    mf = nt.nodes.new("ShaderNodeMath"); mf.operation = "MULTIPLY"; mf.inputs[1].default_value = 0.55
    eff_d = nt.nodes.new("ShaderNodeMath"); eff_d.operation = "ADD"
    sig = nt.nodes.new("ShaderNodeMath"); sig.operation = "MULTIPLY"; sig.inputs[1].default_value = density_mult
    nt.links.new(af.outputs["Fac"], mf.inputs[0])
    nt.links.new(ad.outputs["Fac"], eff_d.inputs[0]); nt.links.new(mf.outputs["Value"], eff_d.inputs[1])
    nt.links.new(eff_d.outputs["Value"], sig.inputs[0])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping"); mp.name = "ComovingMap"
    nh = nt.nodes.new("ShaderNodeTexNoise")
    nh.inputs["Scale"].default_value, nh.inputs["Detail"].default_value, nh.inputs["Roughness"].default_value = 6.5, 2.0, 0.65
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"]); nt.links.new(mp.outputs["Vector"], nh.inputs["Vector"])

    def _map_rng(inp, f0, f1, t0, t1):
        n = nt.nodes.new("ShaderNodeMapRange")
        n.inputs["From Min"].default_value, n.inputs["From Max"].default_value = f0, f1
        n.inputs["To Min"].default_value, n.inputs["To Max"].default_value = t0, t1
        nt.links.new(inp, n.inputs["Value"])
        return n.outputs["Result"]

    # R: Soot albedo detail; G: Blackbody heat (flame + hot temperature core); B: Turbulent edge & embers
    soot_r = nt.nodes.new("ShaderNodeMath"); soot_r.operation = "MULTIPLY"
    nt.links.new(_map_rng(ad.outputs["Fac"], 0.02, 1.35, 0.90, 0.22), soot_r.inputs[0])
    nt.links.new(_map_rng(nh.outputs["Fac"], 0.22, 0.78, 0.72, 1.24), soot_r.inputs[1])

    hb = nt.nodes.new("ShaderNodeValue"); hb.name = "HeatScale"; hb.outputs[0].default_value = 1.0
    hmax = nt.nodes.new("ShaderNodeMath"); hmax.operation = "MAXIMUM"
    nt.links.new(_map_rng(af.outputs["Fac"], 0.02, 0.65, 0.0, 1.35), hmax.inputs[0])
    nt.links.new(_map_rng(at.outputs["Fac"], 0.08, 1.05, 0.0, 1.05), hmax.inputs[1])
    heat_g = nt.nodes.new("ShaderNodeMath"); heat_g.operation = "MULTIPLY"
    nt.links.new(hmax.outputs["Value"], heat_g.inputs[0]); nt.links.new(hb.outputs[0], heat_g.inputs[1])

    ew = nt.nodes.new("ShaderNodeMath"); ew.operation = "MULTIPLY"
    nt.links.new(_map_rng(ad.outputs["Fac"], 0.02, 0.55, 0.95, 0.12), ew.inputs[0])
    nt.links.new(nh.outputs["Fac"], ew.inputs[1])
    eh = nt.nodes.new("ShaderNodeMath"); eh.operation = "MULTIPLY"
    nt.links.new(_map_rng(nh.outputs["Fac"], 0.52, 0.82, 0.0, 1.0), eh.inputs[0])
    nt.links.new(heat_g.outputs["Value"], eh.inputs[1])
    edge_b = nt.nodes.new("ShaderNodeMath"); edge_b.operation = "MAXIMUM"
    nt.links.new(ew.outputs["Value"], edge_b.inputs[0]); nt.links.new(eh.outputs["Value"], edge_b.inputs[1])

    comb = nt.nodes.new("ShaderNodeCombineColor")
    nt.links.new(soot_r.outputs["Value"], comb.inputs["Red"])
    nt.links.new(heat_g.outputs["Value"], comb.inputs["Green"])
    nt.links.new(edge_b.outputs["Value"], comb.inputs["Blue"])

    ab = nt.nodes.new("ShaderNodeVolumeAbsorption"); ab.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)
    em = nt.nodes.new("ShaderNodeEmission")
    add = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(sig.outputs["Value"], ab.inputs["Density"])
    nt.links.new(comb.outputs["Color"], em.inputs["Color"]); nt.links.new(sig.outputs["Value"], em.inputs["Strength"])
    nt.links.new(ab.outputs["Volume"], add.inputs[0]); nt.links.new(em.outputs["Emission"], add.inputs[1])
    nt.links.new(add.outputs["Shader"], out.inputs["Volume"])
    return mat


def bake_fireball_atlases(
    out_dir: Path, tmp_dir: Path, *, device_pref: str = "OPTIX",
    domain_res: int = 72, samples_6way: int = 12, samples_data: int = 2, cell_hi: int = 256,
) -> dict[str, Path]:
    t0 = time.time()
    sim_frames = 54
    scene, _ = _reset_scene(cell_hi, cell_hi, samples_6way, device_pref)
    scene.frame_start, scene.frame_end = 1, sim_frames

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.0, 5.0))
    dom = bpy.context.active_object
    dom.name = "FireballDomain"
    dom.scale = (8.0, 8.0, 10.0)
    bpy.ops.object.transform_apply(scale=True)
    md = dom.modifiers.new("Fluid", "FLUID"); md.fluid_type = "DOMAIN"
    d = md.domain_settings
    d.domain_type, d.resolution_max = "GAS", domain_res
    d.use_adaptive_domain = False
    d.use_noise, d.noise_scale, d.noise_strength, d.noise_pos_scale = True, 2, 1.45, 2.3
    d.vorticity, d.alpha, d.beta = 0.52, -0.04, 1.15
    d.burning_rate, d.flame_smoke, d.flame_vorticity, d.flame_max_temp, d.flame_ignition = 0.28, 1.65, 0.55, 3.6, 0.95
    d.use_dissolve_smoke, d.cfl_condition, d.time_scale = False, 2.0, 0.62
    d.use_collision_border_bottom = False
    d.cache_type, d.cache_frame_start, d.cache_frame_end = "ALL", 1, sim_frames
    d.cache_directory = str(tmp_dir / "fireball_cache")

    emit_specs = [
        ("CoreBurst", (0.0, 0.0, 2.2), 0.65, 2.6, 1.85, 3.4, 1.45, 14),
        ("Lobe1", (0.55, 0.20, 2.1), 0.42, 2.3, 1.65, 3.2, 1.35, 10),
        ("Lobe2", (-0.50, -0.25, 2.3), 0.45, 2.4, 1.65, 3.2, 1.35, 10),
        ("Lobe3", (0.15, -0.50, 2.0), 0.40, 2.2, 1.55, 3.1, 1.25, 10),
        ("Lobe4", (-0.20, 0.48, 2.4), 0.42, 2.3, 1.55, 3.2, 1.30, 10),
    ]
    for ename, loc, rad, fuel0, dens0, temp0, vel0, cutoff in emit_specs:
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=rad, location=loc)
        em = bpy.context.active_object; em.name = ename; em.hide_render = True
        mf = em.modifiers.new("Fluid", "FLUID"); mf.fluid_type = "FLOW"
        f = mf.flow_settings
        f.flow_type, f.flow_behavior, f.subframes, f.surface_distance = "BOTH", "INFLOW", 2, 0.70
        f.use_initial_velocity, f.velocity_normal, f.velocity_random = True, vel0, 0.95
        f.velocity_coord = (0.0, 0.0, 1.25)
        f.fuel_amount, f.density, f.temperature = fuel0, dens0, temp0
        for f_k, vals in ((1, (fuel0, dens0, vel0)), (6, (fuel0 * 0.6, dens0 * 0.6, vel0 * 0.35)), (cutoff, (0.0, 0.0, 0.0))):
            f.fuel_amount, f.density, f.velocity_normal = vals
            for attr in ("fuel_amount", "density", "velocity_normal"):
                f.keyframe_insert(attr, frame=f_k)

    bpy.ops.object.effector_add(type="TURBULENCE", location=(0.0, 0.0, 4.0))
    tb = bpy.context.active_object.field
    tb.strength, tb.size, tb.flow, tb.noise = 1.65, 1.15, 0.5, 0.35
    bpy.ops.object.effector_add(type="DRAG", location=(0.0, 0.0, 4.0))
    dr = bpy.context.active_object.field
    dr.linear_drag, dr.quadratic_drag = 0.72, 0.22

    print(f"[atlas-baker] Baking Mantaflow fireball (res={domain_res}, frames={sim_frames})...", flush=True)
    with bpy.context.temp_override(object=dom, active_object=dom):
        bpy.ops.fluid.bake_all()
    print(f"[atlas-baker] Mantaflow fireball done in {time.time() - t0:.1f}s", flush=True)

    bpy.ops.object.camera_add(location=(0.0, -14.0, 2.8), rotation=(math.pi * 0.5, 0.0, 0.0))
    cam = bpy.context.active_object
    cam.data.type, cam.data.ortho_scale, cam.data.clip_end = "ORTHO", 5.4, 50.0
    scene.camera = cam

    pos_lights = [
        _add_sun("SunPosX", (+1.0, 0.0, 0.0), (1.0, 0.0, 0.0), 4.2),
        _add_sun("SunPosY", (0.0, 0.0, +1.0), (0.0, 1.0, 0.0), 4.2),
        _add_sun("SunPosZ", (0.0, -1.0, 0.0), (0.0, 0.0, 1.0), 4.2),
    ]
    neg_lights = [
        _add_sun("SunNegX", (-1.0, 0.0, 0.0), (1.0, 0.0, 0.0), 4.2),
        _add_sun("SunNegY", (0.0, 0.0, -1.0), (0.0, 1.0, 0.0), 4.2),
        _add_sun("SunNegZ", (0.0, +1.0, 0.0), (0.0, 0.0, 1.0), 4.8),
    ]
    cld = bpy.data.lights.new("CorePoint", type="POINT")
    cld.energy, cld.color, cld.shadow_soft_size = 140.0, (0.0, 1.0, 0.0), 0.45
    core_light = bpy.data.objects.new("CorePoint", cld)
    bpy.context.collection.objects.link(core_light)

    mat_scatter = _make_vol_scatter_mat("FireballScatter", 14.0, 0.30)
    mat_data = _make_fireball_data_mat("FireballData", 14.0)
    dom.data.materials.clear()
    dom.data.materials.append(mat_scatter)

    u_lin = np.linspace(0.0, 1.0, NUM_FRAMES)
    sim_sched = np.clip(np.rint(2.0 + (sim_frames - 3.0) * (0.72 * u_lin + 0.28 * (u_lin ** 1.35))).astype(int), 2, sim_frames - 1)

    # Probe actual Mantaflow voxel density bounds across frames for exact, smooth zero-clipping ortho framing!
    cx_list, cz_list, ext_list = [], [], []
    probe_idx = list(range(0, NUM_FRAMES, 4)) + [NUM_FRAMES - 1]
    p_cx, p_cz, p_ext = [], [], []
    for idx in probe_idx:
        scene.frame_set(int(sim_sched[idx]))
        dg = bpy.context.evaluated_depsgraph_get()
        ed = dom.evaluated_get(dg).modifiers["Fluid"].domain_settings
        arr = np.array(ed.density_grid, dtype=np.float32)
        res = tuple(ed.domain_resolution)
        sc_n = ed.noise_scale if ed.use_noise else 1
        g3 = arr.reshape(res[2] * sc_n, res[1] * sc_n, res[0] * sc_n)
        nz = np.argwhere(g3 > 0.14)
        if len(nz):
            x0, x1 = -4.0 + 8.0 * nz[:, 2].min() / (res[0] * sc_n), -4.0 + 8.0 * nz[:, 2].max() / (res[0] * sc_n)
            z0, z1 = 10.0 * nz[:, 0].min() / (res[2] * sc_n), 10.0 * nz[:, 0].max() / (res[2] * sc_n)
            p_cx.append(0.5 * (x0 + x1)); p_cz.append(0.5 * (z0 + z1)); p_ext.append(max(x1 - x0, z1 - z0, 2.2))
        else:
            p_cx.append(0.0); p_cz.append(3.0); p_ext.append(4.0)
    cx_sm = np.interp(np.arange(NUM_FRAMES), probe_idx, p_cx)
    cz_sm = np.interp(np.arange(NUM_FRAMES), probe_idx, p_cz)
    ext_sm = np.maximum.accumulate(np.interp(np.arange(NUM_FRAMES), probe_idx, p_ext)) * 1.32
    print(f"[atlas-baker] Voxel-framed ortho_scale: {ext_sm[0]:.2f} -> {ext_sm[-1]:.2f} m, z: {cz_sm[0]:.2f} -> {cz_sm[-1]:.2f} m", flush=True)

    exr_tmp = tmp_dir / "render_tmp.exr"
    cell_lo = cell_hi // 2
    margin_hi, margin_lo = _edge_margin_mask(cell_hi, cell_hi, 0.055), _edge_margin_mask(cell_lo, cell_lo, 0.055)
    raw_pos, raw_neg, raw_aoc, raw_dat = [], [], [], []
    bg = scene.world.node_tree.nodes.get("Background")
    comov = mat_data.node_tree.nodes["ComovingMap"]
    hscale = mat_data.node_tree.nodes["HeatScale"]

    def _vis(ls, on: bool):
        for o in ls:
            o.hide_render = not on

    t_ren = time.time()
    for idx in range(NUM_FRAMES):
        sf = int(sim_sched[idx])
        frac = idx / float(NUM_FRAMES - 1)
        scene.frame_set(sf)
        cam.location = (float(cx_sm[idx]), -18.0, float(cz_sm[idx]))
        cam.data.ortho_scale = float(ext_sm[idx])
        core_light.location = (float(cx_sm[idx]), 0.0, float(cz_sm[idx]) - 0.12 * float(ext_sm[idx]))
        comov.inputs["Location"].default_value = (0.0, 0.0, -0.15 * float(cz_sm[idx] - cz_sm[0]))
        if frac < 0.12:
            hs = 1.65 - 1.1 * frac
        elif frac < 0.65:
            hs = 1.52 * ((1.0 - (frac - 0.12) / 0.60) ** 0.72)
        else:
            hs = max(0.0, 0.34 * ((1.0 - (frac - 0.65) / 0.35) ** 1.5))
        hscale.outputs[0].default_value = float(hs)

        dom.data.materials[0] = mat_scatter
        scene.render.resolution_x = scene.render.resolution_y = cell_lo
        scene.cycles.samples = samples_6way
        scene.cycles.use_denoising = True
        _vis(pos_lights, True); _vis(neg_lights, False); core_light.hide_render = True; bg.inputs["Strength"].default_value = 0.0
        raw_pos.append(_render_exr_topdown(scene, exr_tmp))
        _vis(pos_lights, False); _vis(neg_lights, True)
        raw_neg.append(_render_exr_topdown(scene, exr_tmp))
        _vis(neg_lights, False); core_light.hide_render = False
        bg.inputs["Color"].default_value = (1.0, 0.0, 0.0, 1.0); bg.inputs["Strength"].default_value = 1.45
        raw_aoc.append(_render_exr_topdown(scene, exr_tmp))

        dom.data.materials[0] = mat_data
        scene.render.resolution_x = scene.render.resolution_y = cell_hi
        scene.cycles.samples = samples_data
        scene.cycles.use_denoising = False
        core_light.hide_render = True; bg.inputs["Strength"].default_value = 0.0
        raw_dat.append(_render_exr_topdown(scene, exr_tmp))
        if (idx + 1) % 8 == 0 or idx == 0:
            print(f"[atlas-baker] Fireball frame {idx + 1}/{NUM_FRAMES} (sim={sf}) {time.time() - t_ren:.1f}s", flush=True)

    pos_arr, neg_arr, aoc_arr, dat_arr = map(lambda x: np.stack(x, axis=0), (raw_pos, raw_neg, raw_aoc, raw_dat))

    def _tone_dir(ch: np.ndarray, alpha: np.ndarray) -> np.ndarray:
        unp = ch / np.maximum(alpha, 0.04)
        p99 = float(np.percentile(unp[alpha > 0.15], 99.0)) if np.any(alpha > 0.15) else 1.0
        return _clamp01((1.0 - np.exp(-unp * (2.15 / max(p99, 1e-4)))) * _smoothstep(0.0, 0.06, alpha))

    a_lo = _clamp01(pos_arr[..., 3] * margin_lo[None, :, :])
    px, py, pz = _tone_dir(pos_arr[..., 0], a_lo), _tone_dir(pos_arr[..., 1], a_lo), _tone_dir(pos_arr[..., 2], a_lo)
    nx, ny, nz = _tone_dir(neg_arr[..., 0], a_lo), _tone_dir(neg_arr[..., 1], a_lo), _tone_dir(neg_arr[..., 2], a_lo)

    ao_u = aoc_arr[..., 0] / np.maximum(a_lo, 0.04)
    ao_p = float(np.percentile(ao_u[a_lo > 0.15], 98.0)) if np.any(a_lo > 0.15) else 1.0
    ao_ch = np.where(a_lo > 0.02, _clamp01(0.08 + 0.92 * (_clamp01(ao_u / max(ao_p, 1e-4)) ** 0.85)), 1.0)
    co_u = aoc_arr[..., 1] / np.maximum(a_lo, 0.04)
    co_p = float(np.percentile(co_u[a_lo > 0.15], 98.5)) if np.any(a_lo > 0.15) else 1.0
    core_ch = _clamp01((1.0 - np.exp(-co_u * (2.6 / max(co_p, 1e-4)))) * _smoothstep(0.0, 0.08, a_lo))

    a_hi = _clamp01(dat_arr[..., 3] * margin_hi[None, :, :])
    for idx in range(NUM_FRAMES):
        frac = idx / float(NUM_FRAMES - 1)
        if frac > 0.90:
            fade = 1.0 - ((frac - 0.90) / 0.10) ** 1.6 * 0.65
            a_hi[idx] *= fade; a_lo[idx] *= fade

    soot_hi = _clamp01(0.18 + 0.78 * _clamp01(dat_arr[..., 0] / np.maximum(dat_arr[..., 3], 0.05)))
    heat_hi = _clamp01(1.0 - np.exp(-np.maximum(dat_arr[..., 1] / np.maximum(dat_arr[..., 3], 0.05), 0.0) * 1.85))
    edge_hi = _clamp01((dat_arr[..., 2] / np.maximum(dat_arr[..., 3], 0.05)) * 1.15)

    billow_f, pos_f, neg_f, guide_f = [], [], [], []
    for idx in range(NUM_FRAMES):
        rd = _dilate_by_alpha(soot_hi[idx], a_hi[idx], 6)
        gd = _dilate_by_alpha(heat_hi[idx], a_hi[idx], 4) * _smoothstep(0.0, 0.05, a_hi[idx])
        bd = _dilate_by_alpha(edge_hi[idx], a_hi[idx], 4) * _smoothstep(0.0, 0.04, a_hi[idx])
        billow_f.append(np.stack([rd, gd, bd, a_hi[idx]], axis=-1))
        pos_f.append(np.concatenate([_dilate_by_alpha(np.stack([px[idx], py[idx], pz[idx]], -1), a_lo[idx], 5), ao_ch[idx][..., None]], -1))
        neg_f.append(np.concatenate([_dilate_by_alpha(np.stack([nx[idx], ny[idx], nz[idx]], -1), a_lo[idx], 5), core_ch[idx][..., None]], -1))
        guide_f.append(_clamp01(0.45 * _box_downsample2x(soot_hi[idx] * a_hi[idx]) + 0.35 * a_lo[idx] + 0.20 * (0.5 * py[idx] + 0.5 * pz[idx])))

    print("[atlas-baker] Computing dense 64-frame optical flow & toroidal vortex mask...", flush=True)
    flow_f = build_flow_frames(guide_f, [a_lo[i] for i in range(NUM_FRAMES)])

    paths = {k: out_dir / k for k in ("fireball_billow_8x8.png", "fireball_flow_8x8.png", "plume_6way_pos_8x8.png", "plume_6way_neg_8x8.png")}
    _save_rgba_png(_pack_atlas(billow_f), paths["fireball_billow_8x8.png"])
    _save_rgba_png(_pack_atlas(flow_f), paths["fireball_flow_8x8.png"])
    _save_rgba_png(_pack_atlas(pos_f), paths["plume_6way_pos_8x8.png"])
    _save_rgba_png(_pack_atlas(neg_f), paths["plume_6way_neg_8x8.png"])
    print(f"[atlas-baker] Saved Fireball/Flow/6-Way atlases in {time.time() - t0:.1f}s", flush=True)
    return paths


# ---------------------------------------------------------------------------
# Bake 2: Hydrodynamic Water Spire 8x8 (Mantaflow gravity jets + 3D ballistic ribbons)
# ---------------------------------------------------------------------------

def _build_ballistic_trajectories(rng: np.random.Generator, count: int = 1800) -> dict[str, np.ndarray]:
    th = rng.uniform(0.0, 2.0 * math.pi, count)
    core = rng.random(count) < 0.55
    r0 = np.where(core, rng.uniform(0.0, 0.55, count), rng.uniform(0.55, 1.35, count))
    vr = np.where(core, rng.uniform(0.35, 2.4, count), rng.uniform(1.6, 4.4, count))
    vz = np.where(core, rng.uniform(7.5, 13.8, count), rng.uniform(4.2, 9.2, count))
    return {
        "x0": r0 * np.cos(th), "y0": r0 * np.sin(th), "vx0": vr * np.cos(th), "vy0": vr * np.sin(th),
        "vz0": vz, "t0": rng.uniform(0.0, 0.20, count), "drag": rng.uniform(0.28, 0.62, count),
        "width": rng.uniform(0.025, 0.085, count),
    }


def _update_ribbon_mesh(mesh, tr: dict[str, np.ndarray], t_sec: float, rising: bool) -> None:
    dt = t_sec - tr["t0"]
    d = tr["drag"]
    ed = np.exp(-d * np.maximum(dt, 0.0))
    inv_d = 1.0 / d
    x = tr["x0"] + tr["vx0"] * (1.0 - ed) * inv_d
    y = tr["y0"] + tr["vy0"] * (1.0 - ed) * inv_d
    vt = 9.81 * inv_d
    vz = (tr["vz0"] + vt) * ed - vt
    z = 0.25 + (tr["vz0"] + vt) * (1.0 - ed) * inv_d - vt * np.maximum(dt, 0.0)
    sel = (dt > 0.0) & (z > (0.15 if rising else 0.10)) & ((vz > 0.35) if rising else ((vz <= 0.85) & (dt > 0.30)))
    verts, faces = [], []
    for k, i in enumerate(np.nonzero(sel)[0]):
        px, py, pz = float(x[i]), float(y[i]), float(z[i])
        vxi, vzi = float(tr["vx0"][i] * ed[i]), float(vz[i])
        spd = math.hypot(vxi, vzi) + 1e-4
        tx, tz = vxi / spd, vzi / spd
        nx, nz = -tz, tx
        hl = min(0.68, max(0.10, spd * (0.048 if rising else 0.068)))
        hw = float(tr["width"][i]) * (1.0 if rising else 1.25)
        b = k * 4
        verts.extend([
            (px - tx * hl - nx * hw, py, pz - tz * hl - nz * hw),
            (px - tx * hl + nx * hw, py, pz - tz * hl + nz * hw),
            (px + tx * hl + nx * hw, py, pz + tz * hl + nz * hw),
            (px + tx * hl - nx * hw, py, pz + tz * hl - nz * hw),
        ])
        faces.append((b, b + 1, b + 2, b + 3))
    mesh.clear_geometry()
    mesh.from_pydata(verts, [], faces)
    mesh.update()


def bake_water_spire_atlas(
    out_dir: Path, tmp_dir: Path, *, device_pref: str = "OPTIX",
    domain_res: int = 96, samples: int = 24, cell: int = 128,
) -> Path:
    t0 = time.time()
    sim_frames = 68
    scene, _ = _reset_scene(cell, cell, samples, device_pref)
    scene.frame_start, scene.frame_end = 1, sim_frames

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.0, 7.0))
    dom = bpy.context.active_object; dom.name = "WaterDomain"; dom.scale = (11.0, 11.0, 14.0)
    bpy.ops.object.transform_apply(scale=True)
    md = dom.modifiers.new("Fluid", "FLUID"); md.fluid_type = "DOMAIN"
    d = md.domain_settings
    d.domain_type, d.resolution_max = "GAS", domain_res
    d.use_adaptive_domain, d.adapt_margin = True, 5
    d.use_noise, d.noise_scale, d.noise_strength, d.noise_pos_scale = True, 2, 1.5, 3.0
    d.vorticity, d.alpha, d.beta = 1.1, -2.5, 0.0
    d.use_dissolve_smoke, d.dissolve_speed, d.use_dissolve_smoke_log = True, 14, True
    d.use_collision_border_bottom = True
    d.cache_type, d.cache_frame_start, d.cache_frame_end = "ALL", 1, sim_frames
    d.cache_directory = str(tmp_dir / "water_cache")

    for jname, loc, rad, vel_c, cut in [
        ("CenterJet", (0.0, 0.0, 0.45), 0.42, (0.0, 0.0, 9.8), 10),
        ("SideJet1", (0.34, 0.12, 0.40), 0.24, (1.4, 0.5, 7.6), 8),
        ("SideJet2", (-0.32, -0.14, 0.40), 0.24, (-1.4, -0.6, 8.0), 9),
        ("SideJet3", (0.10, -0.32, 0.38), 0.22, (0.6, -1.3, 7.2), 8),
        ("SideJet4", (-0.14, 0.30, 0.38), 0.22, (-0.7, 1.2, 7.4), 8),
        ("BaseCollar", (0.0, 0.0, 0.30), 0.78, (0.0, 0.0, 2.5), 11),
    ]:
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=rad, location=loc)
        em = bpy.context.active_object; em.name = jname; em.hide_render = True
        mf = em.modifiers.new("Fluid", "FLUID"); mf.fluid_type = "FLOW"
        f = mf.flow_settings
        f.flow_type, f.flow_behavior, f.subframes = "SMOKE", "INFLOW", 2
        f.density, f.temperature = (1.3 if jname == "BaseCollar" else 2.2), 0.0
        f.use_initial_velocity, f.velocity_normal, f.velocity_random = True, (1.6 if jname == "BaseCollar" else 0.9), 1.0
        f.velocity_coord = vel_c
        f.keyframe_insert("density", frame=1); f.keyframe_insert("velocity_coord", frame=1)
        f.density, f.velocity_coord = 0.0, (0.0, 0.0, 0.0)
        f.keyframe_insert("density", frame=cut); f.keyframe_insert("velocity_coord", frame=cut)

    bpy.ops.object.effector_add(type="TURBULENCE", location=(0.0, 0.0, 3.0))
    bpy.context.active_object.field.strength, bpy.context.active_object.field.size = 3.2, 0.7

    print(f"[atlas-baker] Baking Mantaflow water spire (res={domain_res}, frames={sim_frames})...", flush=True)
    with bpy.context.temp_override(object=dom, active_object=dom):
        bpy.ops.fluid.bake_all()

    dom.data.materials.clear()
    dom.data.materials.append(_make_vol_scatter_mat("WaterSprayVol", 8.5, 0.45))

    def _make_em_tr(name: str, col: tuple[float, float, float], op: float):
        m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial"); mix = nt.nodes.new("ShaderNodeMixShader"); mix.inputs["Fac"].default_value = op
        tr = nt.nodes.new("ShaderNodeBsdfTransparent"); em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value, em.inputs["Strength"].default_value = (*col, 1.0), 1.0
        nt.links.new(tr.outputs["BSDF"], mix.inputs[1]); nt.links.new(em.outputs["Emission"], mix.inputs[2])
        nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
        return m

    jet_mesh = bpy.data.meshes.new("RisingJets"); jet_obj = bpy.data.objects.new("RisingJets", jet_mesh)
    drop_mesh = bpy.data.meshes.new("FallingCurtain"); drop_obj = bpy.data.objects.new("FallingCurtain", drop_mesh)
    bpy.context.collection.objects.link(jet_obj); bpy.context.collection.objects.link(drop_obj)
    jet_obj.data.materials.append(_make_em_tr("JetMat", (0.0, 1.0, 0.0), 0.36))
    drop_obj.data.materials.append(_make_em_tr("DropMat", (0.0, 0.0, 1.0), 0.32))

    bpy.ops.object.camera_add(location=(0.0, -18.0, 4.8), rotation=(math.pi * 0.5, 0.0, 0.0))
    cam = bpy.context.active_object; cam.data.type, cam.data.ortho_scale = "ORTHO", 11.8; scene.camera = cam
    l_top = _add_sun("WaterTop", (0.25, -0.35, 1.0), (1.0, 0.0, 0.0), 3.8)
    l_rim = _add_sun("WaterRim", (-0.20, 1.0, 0.35), (1.0, 0.0, 0.0), 3.2)

    traj = _build_ballistic_trajectories(np.random.default_rng(19440606), 1800)
    margin = _edge_margin_mask(cell, cell, 0.05)
    exr_tmp = tmp_dir / "water_tmp.exr"
    sim_sched = np.clip(np.rint(2.0 + (sim_frames - 3.0) * np.linspace(0.0, 1.0, NUM_FRAMES)).astype(int), 2, sim_frames)

    vol_f, str_f = [], []
    for idx in range(NUM_FRAMES):
        frac = idx / float(NUM_FRAMES - 1)
        scene.frame_set(int(sim_sched[idx]))
        t_sec = 0.06 + frac * 2.65
        _update_ribbon_mesh(jet_mesh, traj, t_sec, True)
        _update_ribbon_mesh(drop_mesh, traj, t_sec, False)
        dom.hide_render, jet_obj.hide_render, drop_obj.hide_render = False, True, True
        l_top.hide_render = l_rim.hide_render = False; scene.cycles.samples = samples
        vol_f.append(_render_exr_topdown(scene, exr_tmp))
        dom.hide_render, jet_obj.hide_render, drop_obj.hide_render = True, False, False
        l_top.hide_render = l_rim.hide_render = True; scene.cycles.samples = 4; scene.cycles.use_denoising = False
        str_f.append(_render_exr_topdown(scene, exr_tmp))
        scene.cycles.use_denoising = True

    va, sa = np.stack(vol_f, 0), np.stack(str_f, 0)
    # Soft radial dome envelope prevents outer stray Mantaflow mist from ever touching cell borders
    yy_w, xx_w = np.meshgrid(np.linspace(0.0, 1.0, cell, dtype=np.float32), np.linspace(-1.0, 1.0, cell, dtype=np.float32), indexing="ij")
    spire_env = (1.0 - _smoothstep(0.62, 0.92, np.abs(xx_w))) * _smoothstep(0.04, 0.16, yy_w) * (1.0 - _smoothstep(0.92, 0.98, yy_w))
    va_a = _smoothstep(0.14, 0.94, va[..., 3]) * spire_env[None, :, :]
    p99 = float(np.percentile(va[..., 0][va_a > 0.1], 99.0)) if np.any(va_a > 0.1) else 1.0
    foam_r = _clamp01(1.0 - np.exp(-va[..., 0] * (2.4 / max(p99, 1e-4)))) * _smoothstep(0.04, 0.18, va_a)
    jet_g = _clamp01(1.0 - np.exp(-sa[..., 1] * 2.8))
    cur_b = _clamp01(1.0 - np.exp(-sa[..., 2] * 2.6))
    out_f = []
    for idx in range(NUM_FRAMES):
        frac = idx / float(NUM_FRAMES - 1)
        ew, lw = float(_smoothstep(0.58, 0.12, np.array(frac))), float(_smoothstep(0.18, 0.62, np.array(frac)))
        ef = 1.0 if frac < 0.86 else float(1.0 - ((frac - 0.86) / 0.14) ** 1.5 * 0.72)
        rc = _clamp01(foam_r[idx] * 0.85 + 0.35 * jet_g[idx] + 0.25 * cur_b[idx])
        gc = _clamp01(np.maximum(jet_g[idx], foam_r[idx] * 0.45 * ew))
        bc = _clamp01(np.maximum(cur_b[idx], foam_r[idx] * 0.40 * lw))
        ac = _clamp01(np.maximum(va_a[idx], 0.82 * sa[idx, ..., 3])) * margin * ef
        out_f.append(np.concatenate([_dilate_by_alpha(np.stack([rc, gc, bc], -1), ac, 4), ac[..., None]], -1))

    out_path = out_dir / "water_spire_8x8.png"
    _save_rgba_png(_pack_atlas(out_f), out_path)
    print(f"[atlas-baker] Saved water_spire_8x8.png in {time.time() - t0:.1f}s", flush=True)
    return out_path


# ---------------------------------------------------------------------------
# Bake 3: Photoreal Bomb Crater POM (3D Cycles AO + Clods + Exact Height/Normal)
# ---------------------------------------------------------------------------

def _value_noise2d(u: np.ndarray, v: np.ndarray, freq: int, seed: int) -> np.ndarray:
    grid = np.random.default_rng(seed).random((freq + 1, freq + 1), dtype=np.float32)
    grid[-1, :] = grid[0, :]; grid[:, -1] = grid[:, 0]
    x, y = (u % 1.0) * freq, (v % 1.0) * freq
    x0, y0 = np.floor(x).astype(np.int32), np.floor(y).astype(np.int32)
    fx, fy = x - x0, y - y0
    sx, sy = fx * fx * (3.0 - 2.0 * fx), fy * fy * (3.0 - 2.0 * fy)
    return (grid[y0, x0] * (1 - sx) + grid[y0, x0 + 1] * sx) * (1 - sy) + (grid[y0 + 1, x0] * (1 - sx) + grid[y0 + 1, x0 + 1] * sx) * sy


def _fbm2d(u: np.ndarray, v: np.ndarray, base_freq: int, octaves: int, seed: int) -> np.ndarray:
    acc, amp, norm, f = np.zeros_like(u, dtype=np.float32), 0.5, 0.0, base_freq
    for o in range(octaves):
        acc += amp * _value_noise2d(u, v, f, seed + o * 97)
        norm += amp; amp *= 0.52; f *= 2
    return acc / max(norm, 1e-6)


def _voronoi_cracks(u: np.ndarray, v: np.ndarray, cells: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    px = (np.arange(cells)[None, :] + rng.uniform(0.15, 0.85, (cells, cells))).astype(np.float32)
    py = (np.arange(cells)[:, None] + rng.uniform(0.15, 0.85, (cells, cells))).astype(np.float32)
    gx, gy = u * cells, v * cells
    ix, iy = np.clip(np.floor(gx).astype(np.int32), 0, cells - 1), np.clip(np.floor(gy).astype(np.int32), 0, cells - 1)
    d1, d2 = np.full_like(u, 1e6, dtype=np.float32), np.full_like(u, 1e6, dtype=np.float32)
    for dy in (-1, 0, 1):
        ny = np.clip(iy + dy, 0, cells - 1)
        for dx in (-1, 0, 1):
            nx = np.clip(ix + dx, 0, cells - 1)
            dist = np.hypot(gx - px[ny, nx], gy - py[ny, nx])
            closer = dist < d1
            d2 = np.where(closer, d1, np.minimum(d2, dist))
            d1 = np.where(closer, dist, d1)
    return d2 - d1


def bake_crater_pom_atlases(
    out_dir: Path, tmp_dir: Path, *, device_pref: str = "OPTIX", size: int = 1024, samples: int = 32,
) -> dict[str, Path]:
    t0 = time.time()
    lin = np.linspace(-1.0, 1.0, size, dtype=np.float32)
    yy, xx = np.meshgrid(lin, lin, indexing="ij")
    uu, vv = 0.5 * (xx + 1.0), 0.5 * (yy + 1.0)
    rad = np.hypot(xx, yy)
    ang01 = (np.arctan2(yy, xx) + math.pi) / (2.0 * math.pi)

    n_low = _fbm2d(uu, vv, 4, 4, 4101)
    n_mid = _fbm2d(uu, vv, 14, 4, 4202)
    n_fine = _fbm2d(uu, vv, 48, 3, 4303)
    n_grit = _fbm2d(uu, vv, 128, 2, 4404)
    rays = _fbm2d(ang01 % 1.0, np.clip(rad * 0.65, 0.0, 0.999), 18, 4, 4505)
    rays_fine = _fbm2d(ang01 % 1.0, np.clip(rad * 0.65, 0.0, 0.999), 42, 3, 4606)

    r_eff = np.maximum(0.0, rad + 0.055 * (n_low - 0.5) + 0.022 * (n_mid - 0.5) + 0.018 * (rays - 0.5))
    pit = -0.48 * np.exp(-((r_eff / 0.37) ** 2.35))
    berm = 0.44 * np.exp(-(((r_eff - 0.57) / 0.135) ** 2.0)) * (0.72 + 0.55 * n_low + 0.25 * rays)
    wall = _smoothstep(0.14, 0.26, r_eff) * (1.0 - _smoothstep(0.46, 0.56, r_eff))
    steps = np.sin(r_eff * 52.0 + n_mid * 4.5) * 0.024 * wall
    ej_mask = _smoothstep(0.44, 0.58, r_eff) * (1.0 - _smoothstep(0.76, 0.93, r_eff))
    ej_ridge = ((rays - 0.45) * 0.08 + (rays_fine - 0.5) * 0.035) * ej_mask
    micro_h = ((n_mid - 0.5) * 0.055 + (n_fine - 0.5) * 0.025 + (n_grit - 0.5) * 0.010) * (1.0 - _smoothstep(0.78, 0.94, r_eff))

    ca = _voronoi_cracks(uu + 0.03 * n_mid, vv + 0.03 * n_low, 12, 4707)
    cb = _voronoi_cracks(uu - 0.02 * n_fine, vv + 0.02 * n_mid, 24, 4808)
    crack_net = np.maximum(1.0 - _smoothstep(0.0, 0.085, ca), 0.65 * (1.0 - _smoothstep(0.0, 0.075, cb)))
    crack_carve = -0.055 * crack_net * (1.0 - _smoothstep(0.18, 0.44, r_eff))

    outer_blend = 1.0 - _smoothstep(0.84, 0.95, rad)
    height = 0.50 + (pit + berm + steps + ej_ridge + micro_h + crack_carve) * outer_blend
    lo_min, hi_max = float(height.min()), float(height.max())
    height = _clamp01(np.where(height < 0.50, 0.50 - (0.50 - height) * (0.48 / max(0.50 - lo_min, 1e-4)),
                               0.50 + (height - 0.50) * (0.48 / max(hi_max - 0.50, 1e-4))))

    # 3D Cycles mesh + 280 scattered 3D clods for true raytraced micro-AO & clod height
    scene, _ = _reset_scene(size, size, samples, device_pref)
    mres = 256
    hm = height[:: size // mres, :: size // mres]
    yg, xg = np.meshgrid(np.linspace(1.0, -1.0, mres, dtype=np.float32), np.linspace(-1.0, 1.0, mres, dtype=np.float32), indexing="ij")
    verts = np.stack([xg, yg, (hm - 0.50) * 0.52], axis=-1).reshape(-1, 3).tolist()
    faces = [(r * mres + c, r * mres + c + 1, (r + 1) * mres + c + 1, (r + 1) * mres + c) for r in range(mres - 1) for c in range(mres - 1)]
    cmesh = bpy.data.meshes.new("CraterMesh"); cmesh.from_pydata(verts, [], faces); cmesh.update()
    cobj = bpy.data.objects.new("CraterObj", cmesh); bpy.context.collection.objects.link(cobj)

    rng = np.random.default_rng(19440808)
    cverts, cfaces, vo = [], [], 0
    for _ in range(280):
        cr = float(rng.uniform(0.42, 0.78) if rng.random() < 0.65 else rng.uniform(0.08, 0.38))
        ang = float(rng.uniform(0.0, 2.0 * math.pi))
        cx, cy = cr * math.cos(ang), cr * math.sin(ang)
        ix, iy = int(np.clip((cx * 0.5 + 0.5) * (size - 1), 0, size - 1)), int(np.clip((-cy * 0.5 + 0.5) * (size - 1), 0, size - 1))
        cz = (float(height[iy, ix]) - 0.50) * 0.52
        sr = float(rng.uniform(0.008, 0.026)) * (1.2 if cr < 0.65 else 0.75)
        pts = [(cx, cy, cz + sr * float(rng.uniform(0.45, 0.95))), (cx, cy, cz - sr * 0.35)]
        for s in range(6):
            sa = ang + s * (math.pi / 3.0) + float(rng.uniform(-0.2, 0.2))
            rs = sr * float(rng.uniform(0.65, 1.35))
            pts.append((cx + math.cos(sa) * rs, cy + math.sin(sa) * rs, cz + sr * float(rng.uniform(-0.1, 0.35))))
        cverts.extend(pts)
        for s in range(6):
            sn = (s + 1) % 6
            cfaces.extend([(vo, vo + 2 + s, vo + 2 + sn), (vo + 1, vo + 2 + sn, vo + 2 + s)])
        vo += 8
    rmesh = bpy.data.meshes.new("CraterClods"); rmesh.from_pydata(cverts, [], cfaces); rmesh.update()
    robj = bpy.data.objects.new("CraterClods", rmesh); bpy.context.collection.objects.link(robj)

    def _cmat(name: str, is_clod: bool):
        m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        ao = nt.nodes.new("ShaderNodeAmbientOcclusion"); ao.samples = 16; ao.inputs["Distance"].default_value = 0.28
        geom = nt.nodes.new("ShaderNodeNewGeometry"); sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        zm = nt.nodes.new("ShaderNodeMapRange"); zm.inputs["From Min"].default_value, zm.inputs["From Max"].default_value = -0.26, 0.26
        comb = nt.nodes.new("ShaderNodeCombineColor"); comb.inputs["Blue"].default_value = 1.0 if is_clod else 0.0
        em = nt.nodes.new("ShaderNodeEmission"); em.inputs["Strength"].default_value = 1.0
        nt.links.new(geom.outputs["Position"], sep.inputs["Vector"]); nt.links.new(sep.outputs["Z"], zm.inputs["Value"])
        nt.links.new(ao.outputs["AO"], comb.inputs["Red"]); nt.links.new(zm.outputs["Result"], comb.inputs["Green"])
        nt.links.new(comb.outputs["Color"], em.inputs["Color"]); nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
        return m

    cobj.data.materials.append(_cmat("CraterAO", False))
    robj.data.materials.append(_cmat("ClodAO", True))
    bpy.ops.object.camera_add(location=(0.0, 0.0, 4.0), rotation=(0.0, 0.0, 0.0))
    cam = bpy.context.active_object; cam.data.type, cam.data.ortho_scale = "ORTHO", 2.0; scene.camera = cam

    baked = _render_exr_topdown(scene, tmp_dir / "crater_ao.exr")
    ao_cy, z_cy, clod_m = _clamp01(baked[..., 0]), _clamp01(baked[..., 1]), _clamp01(baked[..., 2])
    h_fin = _clamp01(0.50 + (np.where(clod_m > 0.3, np.maximum(height, z_cy), height) - 0.50) * outer_blend)

    dh_dv, dh_du = np.gradient(h_fin)
    nx, ny = -dh_du * 18.0, -dh_dv * 18.0
    inv_l = 1.0 / np.sqrt(nx * nx + ny * ny + 1.0 + 1e-8)
    nx *= inv_l; ny *= inv_l

    ember_cracks = (crack_net ** 1.25) * (1.0 - _smoothstep(0.16, 0.42, r_eff))
    ember_a = _clamp01(np.maximum(ember_cracks * 1.15, np.exp(-((r_eff / 0.22) ** 2.2)) * (0.45 + 0.55 * n_mid) * 0.72) * (1.0 - clod_m * 0.6))
    hn_arr = np.stack([0.5 + 0.5 * nx, 0.5 + 0.5 * ny, h_fin, ember_a], axis=-1)

    sz = 1.0 - _smoothstep(0.14, 0.40, r_eff)
    lz = _smoothstep(0.18, 0.34, r_eff) * (1.0 - _smoothstep(0.46, 0.60, r_eff))
    bz = _smoothstep(0.46, 0.60, r_eff) * (1.0 - _smoothstep(0.74, 0.94, r_eff))
    base_lum = 0.16 * sz + 0.40 * lz + 0.56 * bz + 0.48 * (1.0 - _clamp01(sz + lz + bz))
    grit = (n_mid - 0.5) * 0.14 + (n_fine - 0.5) * 0.12 + (n_grit - 0.5) * 0.08
    rvar = (rays - 0.45) * 0.24 * ej_mask + (rays_fine - 0.5) * 0.09 * ej_mask
    lum = _clamp01((base_lum + grit + rvar + clod_m * (0.04 + 0.06 * n_fine) - 0.14 * ember_cracks) * (0.48 + 0.56 * ao_cy))

    def _srgb(c: np.ndarray) -> np.ndarray:
        return _clamp01(np.where(c <= 0.0031308, c * 12.92, 1.055 * (np.maximum(c, 1e-6) ** (1.0 / 2.4)) - 0.055))

    ray_reach = 0.80 + 0.13 * rays + 0.04 * (n_mid - 0.5)
    cov_a = _clamp01(np.maximum(1.0 - _smoothstep(ray_reach - 0.18, np.minimum(ray_reach, 0.94), rad),
                                1.0 - _smoothstep(0.58, 0.72, r_eff)) * (1.0 - _smoothstep(0.91, 0.965, rad)))
    alb_arr = np.stack([_srgb(lum * (1.03 + 0.03 * (n_low - 0.5))), _srgb(lum), _srgb(lum * (0.95 - 0.02 * (n_low - 0.5))), cov_a], axis=-1)

    paths = {"crater_pom_albedo.png": out_dir / "crater_pom_albedo.png", "crater_pom_height_normal.png": out_dir / "crater_pom_height_normal.png"}
    _save_rgba_png(alb_arr, paths["crater_pom_albedo.png"])
    _save_rgba_png(hn_arr, paths["crater_pom_height_normal.png"])
    print(f"[atlas-baker] Saved crater POM atlases in {time.time() - t0:.1f}s", flush=True)
    return paths


# ---------------------------------------------------------------------------
# Validation, BC7 quantization audit & <= 1200 px contact sheets
# ---------------------------------------------------------------------------

def _simulate_bc7_4x4_rmse(img_f32: np.ndarray) -> float:
    h, w, c = img_f32.shape
    bl = img_f32[: (h // 4) * 4, : (w // 4) * 4, :].reshape(h // 4, 4, w // 4, 4, c).transpose(0, 2, 1, 3, 4).reshape(-1, 16, c)
    lo, hi = bl.min(axis=1, keepdims=True), bl.max(axis=1, keepdims=True)
    t = np.rint(np.clip((bl - lo) / np.maximum(hi - lo, 1e-6), 0.0, 1.0) * 7.0) / 7.0
    return float(np.sqrt(np.mean((bl - (lo + t * (hi - lo))) ** 2)))


def _write_contact_sheets(loaded: dict[str, np.ndarray], contact_dir: Path) -> None:
    from PIL import Image

    def _save(arr_rgb: np.ndarray, name: str, max_dim: int = 1024) -> None:
        im = Image.fromarray(np.clip(np.rint(arr_rgb * 255.0), 0, 255).astype(np.uint8), mode="RGB")
        if max(im.size) > max_dim:
            im = im.resize((max_dim, max_dim), Image.Resampling.LANCZOS)
        im.save(contact_dir / name, format="PNG", optimize=True)

    def _q3(rgb: np.ndarray, q: int = 512) -> np.ndarray:
        im = Image.fromarray(np.clip(rgb * 255, 0, 255).astype(np.uint8)).resize((q, q), Image.Resampling.LANCZOS)
        return np.asarray(im, dtype=np.float32) / 255.0

    if "fireball_billow_8x8.png" in loaded:
        fb = loaded["fireball_billow_8x8.png"]
        s, h, e, a = fb[..., 0], fb[..., 1], fb[..., 2], fb[..., 3]
        comp = np.stack([
            0.14 * (1 - a) + a * _clamp01(s * 0.42 + _clamp01(h * 2.2) * 1.15 + e * h * 0.4),
            0.18 * (1 - a) + a * _clamp01(s * 0.42 + _clamp01((h - 0.25) * 1.9) * 1.05 + e * h * 0.2),
            0.24 * (1 - a) + a * _clamp01(s * 0.42 + _clamp01((h - 0.62) * 2.6)),
        ], axis=-1)
        _save(comp, "preview_fireball_composite.png")
        quad = np.zeros((1024, 1024, 3), dtype=np.float32)
        quad[:512, :512] = _q3(np.repeat(s[..., None], 3, -1))
        quad[:512, 512:] = _q3(np.stack([h, h ** 1.8, h ** 3.5], -1))
        quad[512:, :512] = _q3(np.repeat(e[..., None], 3, -1))
        quad[512:, 512:] = _q3(np.repeat(a[..., None], 3, -1))
        _save(quad, "preview_fireball_channels.png")

    if all(k in loaded for k in ("plume_6way_pos_8x8.png", "plume_6way_neg_8x8.png", "fireball_flow_8x8.png")):
        pos, neg, fl = loaded["plume_6way_pos_8x8.png"], loaded["plume_6way_neg_8x8.png"], loaded["fireball_flow_8x8.png"]
        quad = np.zeros((1024, 1024, 3), dtype=np.float32)
        quad[:512, :512] = _q3(pos[..., :3])
        quad[:512, 512:] = _q3(neg[..., :3])
        quad[512:, :512] = _q3(np.stack([pos[..., 3], neg[..., 3], np.zeros_like(pos[..., 3])], -1))
        quad[512:, 512:] = _q3(fl[..., :3])
        _save(quad, "preview_6way_and_flow.png")

    if "water_spire_8x8.png" in loaded:
        ws = loaded["water_spire_8x8.png"]
        r, g, b, a = ws[..., 0], ws[..., 1], ws[..., 2], ws[..., 3]
        _save(np.stack([
            0.08 * (1 - a) + a * _clamp01(0.75 * r + 0.35 * g + 0.20 * b),
            0.14 * (1 - a) + a * _clamp01(0.84 * r + 0.40 * g + 0.30 * b),
            0.22 * (1 - a) + a * _clamp01(0.92 * r + 0.45 * g + 0.42 * b),
        ], -1), "preview_water_spire.png")

    if "crater_pom_albedo.png" in loaded and "crater_pom_height_normal.png" in loaded:
        ca, ch = loaded["crater_pom_albedo.png"], loaded["crater_pom_height_normal.png"]
        bg = np.array([0.32, 0.38, 0.24], dtype=np.float32)[None, None, :]
        nx, ny = ch[..., 0] * 2.0 - 1.0, ch[..., 1] * 2.0 - 1.0
        nz = np.sqrt(np.maximum(0.0, 1.0 - nx * nx - ny * ny))
        quad = np.zeros((1024, 1024, 3), dtype=np.float32)
        quad[:512, :512] = _q3(bg * (1 - ca[..., 3:4]) + ca[..., :3] * ca[..., 3:4])
        quad[:512, 512:] = _q3(np.stack([ch[..., 0], ch[..., 1], 0.5 + 0.5 * nz], -1))
        quad[512:, :512] = _q3(np.repeat(ch[..., 2:3], 3, -1))
        quad[512:, 512:] = _q3(np.stack([ch[..., 3], ch[..., 3] ** 1.8, ch[..., 3] ** 3.2], -1))
        _save(quad, "preview_crater_pom.png")


def validate_atlases(out_dir: Path, contact_dir: Path | None = None) -> int:
    from PIL import Image

    errors: list[str] = []
    report: dict[str, object] = {}
    total_bytes = 0
    loaded: dict[str, np.ndarray] = {}

    for name, (ew, eh) in EXPECTED_ATLASES.items():
        p = out_dir / name
        if not p.is_file():
            errors.append(f"Missing atlas: {p}"); continue
        sz = p.stat().st_size; total_bytes += sz; im = Image.open(p)
        if im.size != (ew, eh): errors.append(f"{name}: expected {(ew, eh)}, got {im.size}")
        if im.mode != "RGBA": errors.append(f"{name}: expected RGBA, got {im.mode}")
        arr = np.asarray(im.convert("RGBA"), dtype=np.float32) / 255.0
        loaded[name] = arr
        report[name] = {"bytes": sz, "mib": round(sz / (1024 * 1024), 3), "bc7_rmse": round(_simulate_bc7_4x4_rmse(arr), 5)}

    total_mib = total_bytes / (1024 * 1024); report["total_mib"] = round(total_mib, 3)
    if total_mib > 15.0: errors.append(f"Total size {total_mib:.2f} MiB exceeds 15.0 MiB target")

    for fn in ("fireball_billow_8x8.png", "water_spire_8x8.png"):
        if fn not in loaded: continue
        a, cell = loaded[fn][..., 3], loaded[fn].shape[0] // GRID
        mb = max(max(float(a[r * cell, c * cell : (c + 1) * cell].max()), float(a[(r + 1) * cell - 1, c * cell : (c + 1) * cell].max()),
                     float(a[r * cell : (r + 1) * cell, c * cell].max()), float(a[r * cell : (r + 1) * cell, (c + 1) * cell - 1].max()))
                 for r in range(GRID) for c in range(GRID))
        max_fill = max(float(a[r * cell : (r + 1) * cell, c * cell : (c + 1) * cell].mean()) for r in range(GRID) for c in range(GRID))
        report[f"{fn}_max_border_alpha"] = round(mb, 4)
        report[f"{fn}_max_cell_fill"] = round(max_fill, 4)
        if mb > 0.02: errors.append(f"{fn}: tile border clipping ({mb:.4f} > 0.02)")
        if max_fill > 0.72: errors.append(f"{fn}: plume fills cell square ({max_fill:.3f} > 0.72)")

    if "plume_6way_pos_8x8.png" in loaded and "plume_6way_neg_8x8.png" in loaded:
        pos, neg = loaded["plume_6way_pos_8x8.png"], loaded["plume_6way_neg_8x8.png"]
        diffs = [round(float(np.mean(np.abs(pos[..., i] - neg[..., i]))), 4) for i in range(3)]
        report["6way_mean_abs_diff_xyz"] = diffs
        if min(diffs) < 0.03: errors.append(f"6-way directional contrast too low: {diffs}")

    if "fireball_flow_8x8.png" in loaded:
        fl = loaded["fireball_flow_8x8.png"]
        if float(fl[..., 3].min()) < 0.99: errors.append(f"fireball_flow_8x8.png alpha min {fl[..., 3].min():.3f} < 0.99")
        vx, vy = (fl[..., 0] - 0.5) * 2.0, (fl[..., 1] - 0.5) * 2.0
        rms = [round(float(np.sqrt(np.mean(vx * vx))), 4), round(float(np.sqrt(np.mean(vy * vy))), 4)]
        report["flow_rms_xy"], report["flow_vortex_max"] = rms, round(float(fl[..., 2].max()), 4)
        if max(rms) < 0.015: errors.append(f"Optical flow magnitude unexpectedly low: {rms}")

    if "crater_pom_albedo.png" in loaded and "crater_pom_height_normal.png" in loaded:
        ca, ch = loaded["crater_pom_albedo.png"], loaded["crater_pom_height_normal.png"]
        h = ch[..., 2]
        ea = max(float(ca[0, :, 3].max()), float(ca[-1, :, 3].max()), float(ca[:, 0, 3].max()), float(ca[:, -1, 3].max()))
        oh = float(np.mean([h[2, :].mean(), h[-3, :].mean(), h[:, 2].mean(), h[:, -3].mean()]))
        report["crater_stats"] = {"h_min": round(float(h.min()), 4), "h_outer": round(oh, 4), "h_max": round(float(h.max()), 4), "edge_alpha": round(ea, 4), "ember_max": round(float(ch[..., 3].max()), 4)}
        if h.min() > 0.08 or h.max() < 0.85 or abs(oh - 0.50) > 0.03: errors.append(f"Crater height range out of spec: {report['crater_stats']}")
        if ea > 0.01: errors.append(f"Crater albedo edge alpha clipping: {ea:.4f}")

    if contact_dir is not None and loaded:
        contact_dir.mkdir(parents=True, exist_ok=True)
        _write_contact_sheets(loaded, contact_dir)

    print(json.dumps({"ok": not errors, "report": report, "errors": errors}, indent=2))
    return 1 if errors else 0


# ---------------------------------------------------------------------------
# Google AI Ultra Colab L4 offload orchestrator (guaranteed VM teardown!)
# ---------------------------------------------------------------------------

def run_on_colab(
    out_dir: Path, *, gpu: str = "L4", domain_res: int = 128, water_res: int = 96,
    samples_6way: int = 36, stage_dir: Path | None = None,
) -> int:
    sys.path.insert(0, str(REPO_ROOT / "tools"))
    from colab.colab_runner import ColabSession, choose_hardware, pack_inputs_tarball

    stage = stage_dir or (REPO_ROOT / "build" / "colab_blender" / "0088-atlases")
    stage.mkdir(parents=True, exist_ok=True)
    spec = choose_hardware("blender-bake", gpu_override=gpu)
    cfg = {"ver": BLENDER_VERSION, "url": BLENDER_URL, "ua": GENERIC_UA, "dres": domain_res, "wres": water_res, "s6": samples_6way}
    remote_py = (
        "import json, pathlib, subprocess, sys, tarfile, urllib.request\n"
        f"CFG = json.loads({json.dumps(json.dumps(cfg))})\n"
        "work = pathlib.Path('/content/job'); work.mkdir(parents=True, exist_ok=True)\n"
        "with tarfile.open('/content/inputs.tar.gz', 'r:gz') as tf: tf.extractall(work)\n"
        "bbin = pathlib.Path(f'/content/blender-{CFG[\"ver\"]}-linux-x64/blender')\n"
        "if not bbin.exists():\n"
        "    arc = pathlib.Path('/content/blender.tar.xz')\n"
        "    req = urllib.request.Request(CFG['url'], headers={'User-Agent': CFG['ua']})\n"
        "    with urllib.request.urlopen(req) as r, open(arc, 'wb') as fh:\n"
        "        while True:\n"
        "            c = r.read(1 << 20)\n"
        "            if not c: break\n"
        "            fh.write(c)\n"
        "    subprocess.run(['tar', '-xf', str(arc), '-C', '/content'], check=True)\n"
        "odir = work / 'game/assets/vfx/explosions'\n"
        "cmd = [str(bbin), '--background', '--python', str(work / 'tools/textures/gen_explosion_atlases.py'), '--',\n"
        "       '--out-dir', str(odir), '--device', 'OPTIX', '--domain-res', str(CFG['dres']),\n"
        "       '--water-res', str(CFG['wres']), '--samples-6way', str(CFG['s6'])]\n"
        "print('RUN:', ' '.join(cmd), flush=True)\n"
        "subprocess.run(cmd, cwd=str(work), check=True)\n"
        "# Refine optical flow using OpenCV Farneback in Colab host Python + optimize PNG compression\n"
        "sys.path.insert(0, str(work / 'tools/textures'))\n"
        "import numpy as np, gen_explosion_atlases as gea\n"
        "from PIL import Image\n"
        "fb = np.asarray(Image.open(odir / 'fireball_billow_8x8.png').convert('RGBA'), dtype=np.float32) / 255.0\n"
        "p6 = np.asarray(Image.open(odir / 'plume_6way_pos_8x8.png').convert('RGBA'), dtype=np.float32) / 255.0\n"
        "fb_f, p6_f = gea._unpack_atlas(fb), gea._unpack_atlas(p6)\n"
        "guides, alphas = [], []\n"
        "for i in range(len(fb_f)):\n"
        "    ds = gea._box_downsample2x(fb_f[i])\n"
        "    alphas.append(ds[..., 3])\n"
        "    guides.append(gea._clamp01(0.45 * ds[..., 0] * ds[..., 3] + 0.35 * ds[..., 3] + 0.20 * (0.5 * p6_f[i][..., 1] + 0.5 * p6_f[i][..., 2])))\n"
        "gea._save_rgba_png(gea._pack_atlas(gea.build_flow_frames(guides, alphas)), odir / 'fireball_flow_8x8.png')\n"
        "for png in sorted(odir.glob('*.png')):\n"
        "    Image.open(png).convert('RGBA').save(png, format='PNG', optimize=True, compress_level=9)\n"
        "    print('PACKED:', png.name, png.stat().st_size, flush=True)\n"
        "with tarfile.open('/content/outputs.tar.gz', 'w:gz') as tf:\n"
        "    for p in sorted(odir.glob('*')):\n"
        "        if p.is_file(): tf.add(p, arcname=p.name)\n"
    )
    with tempfile.TemporaryDirectory(prefix="is_0088_colab_") as tmp:
        tar_in = Path(tmp) / "inputs.tar.gz"
        pack_inputs_tarball(REPO_ROOT, ["tools/textures/gen_explosion_atlases.py"], tar_in)
        out_tar = stage / "outputs.tar.gz"
        with ColabSession("is-0088-atlases", spec, config_path=COLAB_CONFIG_PATH, keep=False) as sess:
            sess.upload(tar_in, "/content/inputs.tar.gz")
            sess.exec_python(remote_py, timeout=0.0)
            sess.download("/content/outputs.tar.gz", out_tar)
        out_dir.mkdir(parents=True, exist_ok=True)
        with tarfile.open(out_tar, "r:gz") as tf:
            tf.extractall(stage / "extracted")
        for f in sorted((stage / "extracted").glob("*")):
            if f.is_file():
                shutil.copy2(f, out_dir / f.name)
    print(f"[atlas-baker] Colab L4 outputs staged at {stage} and copied to {out_dir}", flush=True)
    return 0


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    raw = sys.argv[1:] if argv is None else list(argv)
    if argv is None and "--" in raw: raw = raw[raw.index("--") + 1 :]
    p = argparse.ArgumentParser(description="Bake or validate Spec 0088 explosion VFX atlases.")
    for fl, kw in (("--out-dir", {"type": Path, "default": DEFAULT_OUT_DIR}), ("--colab", {"action": "store_true"}),
                   ("--gpu", {"default": "L4"}), ("--validate", {"action": "store_true"}), ("--contact-sheets", {"type": Path, "default": None}),
                   ("--device", {"default": "OPTIX", "choices": ("OPTIX", "CUDA", "CPU")}), ("--domain-res", {"type": int, "default": 128}),
                   ("--water-res", {"type": int, "default": 96}), ("--samples-6way", {"type": int, "default": 36}),
                   ("--only", {"choices": ("all", "fireball", "water", "crater"), "default": "all"})):
        p.add_argument(fl, **kw)
    return p.parse_args(raw)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    if args.colab: return run_on_colab(args.out_dir, gpu=args.gpu, domain_res=args.domain_res, water_res=args.water_res, samples_6way=args.samples_6way)
    if args.validate or args.contact_sheets is not None: return validate_atlases(args.out_dir, args.contact_sheets)
    global bpy  # noqa: PLW0603
    import bpy  # type: ignore
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "LICENSE").write_text(LICENSE_TEXT, encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix="is_explosion_bake_") as tmp_s:
        td = Path(tmp_s)
        if args.only in ("all", "fireball"): bake_fireball_atlases(args.out_dir, td, device_pref=args.device, domain_res=args.domain_res, samples_6way=args.samples_6way)
        if args.only in ("all", "water"): bake_water_spire_atlas(args.out_dir, td, device_pref=args.device, domain_res=args.water_res, samples=max(16, args.samples_6way * 2 // 3))
        if args.only in ("all", "crater"): bake_crater_pom_atlases(args.out_dir, td, device_pref=args.device, samples=max(24, args.samples_6way))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
