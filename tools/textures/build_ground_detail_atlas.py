#!/usr/bin/env python3
"""Build 8 seamless European summer biome micro-detail textures and normal maps.

Offline geodata-derived texture atlas builder (Approach A in
docs/research/europe-aerial-ground-detail.md). Extracts visually audited,
road-free, building-free, uniform natural sub-crops from verified open-licensed
European national orthophoto samples (manifest.json + images/*.jpg), synthesizes
512x512 stationary toroidally seamless micro-textures via Heitz-Neyret (2018)
variance-preserving toroidal stochastic patch splatting, applies periodic FFT
high-pass DC normalization so local means converge strictly to 0.5 (preserving
100% of Sentinel-2 macro colours), and derives Sobel tangent-space normal maps.

Outputs under game/assets/terrain/detail/:
  - ground_detail_<0..7>_<name>.png        (512x512 RGBA8: RGB = DC-neutral detail, A = roughness)
  - ground_detail_<0..7>_<name>_normal.png (512x512 RGB8:  tangent-space normal map)

Usage:
  python3 tools/textures/build_ground_detail_atlas.py
  python3 tools/textures/build_ground_detail_atlas.py --self-test
  python3 tools/textures/build_ground_detail_atlas.py --montage /tmp/detail_tiles_check.png
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SAMPLES_DIR = Path.home() / ".cache" / "iron-skies" / "europe-aerial-samples"
DEFAULT_OUT_DIR = ROOT / "game" / "assets" / "terrain" / "detail"

TILE_SIZE = 512


@dataclass(frozen=True)
class CropSpec:
    sample_id: str
    box: tuple[int, int, int, int]  # (x0, y0, x1, y1) strictly uniform natural region
    rotate_k: int = 0               # 90-degree CCW rotations to align directional grain
    weight: float = 1.0             # sampling probability weight across biome sources


@dataclass(frozen=True)
class BiomeSpec:
    index: int
    name: str
    description: str
    crops: tuple[CropSpec, ...]
    seed: int
    allow_rot90: bool               # False for directional furrows; True for isotropic biomes
    splat_radius: int               # toroidal patch radius in pixels
    hp_cutoff_cycles: float         # periodic FFT high-pass cutoff (cycles / 512 px)
    target_luma_std: float          # target high-pass luminance std in [0, 1] units
    chroma_scale: float             # relative chroma retention vs luminance
    rough_base: float               # base roughness in [0.69, 0.97]
    rough_spread: float             # micro roughness variation around base
    normal_strength: float          # Sobel tangent-space normal strength
    normal_blur_px: float           # pre-Sobel Gaussian smoothing in px


# Visually audited, strictly uniform, building-free, road-free, ditch-free natural crops.
BIOME_SPECS: tuple[BiomeSpec, ...] = (
    BiomeSpec(
        index=0,
        name="temperate_pasture",
        description="Lush European meadow grass, subtle grazing and mowing micro-texture",
        crops=(
            CropSpec("normandy_bayeux_pastures", (416, 472, 596, 592), weight=0.50),
            CropSpec("cz_bohemia_village_pond", (464, 336, 720, 480), weight=0.30),
            CropSpec("nl_friesland_meadows", (608, 16, 704, 112), weight=0.20),
        ),
        seed=194400,
        allow_rot90=True,
        splat_radius=56,
        hp_cutoff_cycles=10.0,
        target_luma_std=0.095,
        chroma_scale=0.55,
        rough_base=0.86,
        rough_spread=0.075,
        normal_strength=4.2,
        normal_blur_px=0.75,
    ),
    BiomeSpec(
        index=1,
        name="arable_furrows",
        description="Parallel European crop furrows, tractor tramlines and tilled soil",
        crops=(
            CropSpec("cz_polabi_strip_fields", (304, 608, 784, 912), rotate_k=0, weight=0.45),
            CropSpec("pl_wielkopolska_grain", (608, 224, 864, 416), rotate_k=0, weight=0.35),
            CropSpec("fr_beauce_loire_grain", (368, 424, 520, 560), rotate_k=0, weight=0.20),
        ),
        seed=194401,
        allow_rot90=False,
        splat_radius=68,
        hp_cutoff_cycles=8.5,
        target_luma_std=0.108,
        chroma_scale=0.42,
        rough_base=0.84,
        rough_spread=0.085,
        normal_strength=5.2,
        normal_blur_px=0.65,
    ),
    BiomeSpec(
        index=2,
        name="bocage_verge",
        description="Damp Western European field margins, rough pasture and scattered brush",
        crops=(
            CropSpec("normandy_bayeux_pastures", (416, 472, 596, 592), weight=0.45),
            CropSpec("normandy_villers_bocage", (448, 416, 688, 480), weight=0.30),
            CropSpec("de_nrw_niederrhein_fields", (808, 520, 960, 672), weight=0.25),
        ),
        seed=194402,
        allow_rot90=True,
        splat_radius=54,
        hp_cutoff_cycles=10.5,
        target_luma_std=0.106,
        chroma_scale=0.55,
        rough_base=0.88,
        rough_spread=0.075,
        normal_strength=5.4,
        normal_blur_px=0.72,
    ),
    BiomeSpec(
        index=3,
        name="forest_floor_temperate",
        description="Mottled temperate woodland clearing turf, heath and needle/leaf litter",
        crops=(
            CropSpec("nl_veluwe_heath_wood", (512, 32, 960, 480), weight=0.45),
            CropSpec("de_by_bavarian_forest", (560, 64, 880, 384), weight=0.30),
            CropSpec("fr_ardennes_meuse_woods", (512, 368, 864, 720), weight=0.25),
        ),
        seed=194403,
        allow_rot90=True,
        splat_radius=72,
        hp_cutoff_cycles=11.0,
        target_luma_std=0.115,
        chroma_scale=0.55,
        rough_base=0.91,
        rough_spread=0.060,
        normal_strength=5.8,
        normal_blur_px=0.75,
    ),
    BiomeSpec(
        index=4,
        name="alpine_meadow_scree",
        description="Short subalpine upland pasture mixed with fine alpine gravel and scree",
        crops=(
            CropSpec("ch_engadin_scree_rock", (464, 24, 856, 336), weight=0.55),
            CropSpec("ch_engadin_scree_rock", (48, 64, 376, 336), weight=0.30),
            CropSpec("de_by_karwendel_foothills", (64, 224, 384, 544), weight=0.15),
        ),
        seed=194404,
        allow_rot90=True,
        splat_radius=68,
        hp_cutoff_cycles=11.0,
        target_luma_std=0.118,
        chroma_scale=0.48,
        rough_base=0.87,
        rough_spread=0.085,
        normal_strength=6.4,
        normal_blur_px=0.70,
    ),
    BiomeSpec(
        index=5,
        name="mediterranean_dry",
        description="Warm dry Mediterranean earth, limestone outcrops and garrigue scrub tufts",
        crops=(
            CropSpec("fr_provence_luberon_scrub", (32, 160, 480, 544), weight=0.45),
            CropSpec("fr_provence_luberon_scrub", (512, 160, 944, 544), weight=0.35),
            CropSpec("es_aragon_foothills", (88, 448, 248, 592), weight=0.20),
        ),
        seed=194405,
        allow_rot90=True,
        splat_radius=64,
        hp_cutoff_cycles=11.0,
        target_luma_std=0.115,
        chroma_scale=0.50,
        rough_base=0.82,
        rough_spread=0.085,
        normal_strength=6.0,
        normal_blur_px=0.70,
    ),
    BiomeSpec(
        index=6,
        name="coastal_dune_marsh",
        description="Windblown North Sea marram dunes, sandy slacks and tidal silt ripples",
        crops=(
            CropSpec("nl_texel_dunes_coast", (16, 16, 352, 336), weight=0.60),
            CropSpec("fr_somme_estuary_saltmarsh", (640, 24, 960, 288), weight=0.40),
        ),
        seed=194406,
        allow_rot90=True,
        splat_radius=68,
        hp_cutoff_cycles=10.5,
        target_luma_std=0.105,
        chroma_scale=0.48,
        rough_base=0.79,
        rough_spread=0.095,
        normal_strength=5.0,
        normal_blur_px=0.75,
    ),
    BiomeSpec(
        index=7,
        name="rural_soil_track",
        description="Compacted rural soil, village-margin orchard grass and garden plots",
        crops=(
            CropSpec("fr_normandy_rural_village", (256, 784, 424, 968), weight=0.40),
            CropSpec("cz_bohemia_village_pond", (576, 672, 816, 864), weight=0.40),
            CropSpec("de_by_franconia_village", (0, 864, 116, 1016), weight=0.20),
        ),
        seed=194407,
        allow_rot90=True,
        splat_radius=54,
        hp_cutoff_cycles=10.5,
        target_luma_std=0.098,
        chroma_scale=0.50,
        rough_base=0.83,
        rough_spread=0.085,
        normal_strength=4.6,
        normal_blur_px=0.75,
    ),
)


def _fft_gaussian_lowpass(img: np.ndarray, sigma_px: float) -> np.ndarray:
    """Periodic 2D Gaussian low-pass filter on (H, W) or (H, W, C) float32 array."""
    h, w = img.shape[:2]
    fy = np.fft.fftfreq(h).astype(np.float32)
    fx = np.fft.fftfreq(w).astype(np.float32)
    gx, gy = np.meshgrid(fx, fy)
    kernel = np.exp(-2.0 * (math.pi * sigma_px) ** 2 * (gx * gx + gy * gy)).astype(np.float32)
    if img.ndim == 2:
        return np.real(np.fft.ifft2(np.fft.fft2(img) * kernel)).astype(np.float32)
    out = np.empty_like(img, dtype=np.float32)
    for c in range(img.shape[2]):
        out[:, :, c] = np.real(np.fft.ifft2(np.fft.fft2(img[:, :, c]) * kernel)).astype(np.float32)
    return out


def _reflect_gaussian_lowpass(img: np.ndarray, sigma_px: float) -> np.ndarray:
    """Mirror-padded Gaussian low-pass filter for non-periodic source crops."""
    pad = max(16, int(math.ceil(sigma_px * 3.0)))
    h, w = img.shape[:2]
    pad_y = min(pad, h - 1)
    pad_x = min(pad, w - 1)
    padded = np.pad(img, ((pad_y, pad_y), (pad_x, pad_x), (0, 0)), mode="reflect")
    blurred = _fft_gaussian_lowpass(padded, sigma_px)
    return blurred[pad_y : pad_y + h, pad_x : pad_x + w, :]


def _load_clean_hp_crop(samples_dir: Path, spec: CropSpec) -> np.ndarray:
    """Load audited natural crop, normalize macro brightness/contrast, return zero-mean float32 RGB."""
    img_path = samples_dir / "images" / f"{spec.sample_id}.jpg"
    with Image.open(img_path) as im:
        crop = im.convert("RGB").crop(spec.box)
        if spec.rotate_k % 4 != 0:
            crop = crop.rotate(90 * (spec.rotate_k % 4), expand=True)
        arr = np.asarray(crop, dtype=np.float32) / 255.0

    # Remove macro trends within the source crop so all splats share identical neutral mean & contrast.
    low = _reflect_gaussian_lowpass(arr, sigma_px=18.0)
    hp = arr - low
    luma = 0.299 * hp[:, :, 0] + 0.587 * hp[:, :, 1] + 0.114 * hp[:, :, 2]
    std = float(luma.std())
    if std > 1e-5:
        hp *= 0.10 / std
    return hp


def _fft_highpass_periodic(tile: np.ndarray, cutoff_cycles: float) -> np.ndarray:
    """Exact periodic Fourier high-pass filter eliminating macro low-frequency blotches."""
    h, w, c = tile.shape
    fy = np.fft.fftfreq(h).astype(np.float32) * h
    fx = np.fft.fftfreq(w).astype(np.float32) * w
    gx, gy = np.meshgrid(fx, fy)
    r2 = gx * gx + gy * gy
    ratio2 = r2 / max(cutoff_cycles * cutoff_cycles, 1.0)
    hp_filter = (1.0 - np.exp(-0.5 * ratio2 * ratio2)).astype(np.float32)
    hp_filter[0, 0] = 0.0
    out = np.empty_like(tile, dtype=np.float32)
    for ch in range(c):
        spec = np.fft.fft2(tile[:, :, ch])
        out[:, :, ch] = np.real(np.fft.ifft2(spec * hp_filter)).astype(np.float32)
    return out


def _normal_from_height(height: np.ndarray, strength: float) -> np.ndarray:
    """Periodic Sobel tangent-space normal map (RGB uint8) matching gen_terrain_rock_textures.py."""
    hl = np.roll(height, 1, axis=1)
    hr = np.roll(height, -1, axis=1)
    hu = np.roll(height, 1, axis=0)
    hd = np.roll(height, -1, axis=0)
    hul = np.roll(hu, 1, axis=1)
    hur = np.roll(hu, -1, axis=1)
    hdl = np.roll(hd, 1, axis=1)
    hdr = np.roll(hd, -1, axis=1)

    gx = ((hur + 2.0 * hr + hdr) - (hul + 2.0 * hl + hdl)) * (0.125 * strength)
    gy = ((hdl + 2.0 * hd + hdr) - (hul + 2.0 * hu + hur)) * (0.125 * strength)

    nx = -gx
    ny = -gy
    nz = np.ones_like(nx)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    rgb = np.stack([nx * inv * 0.5 + 0.5, ny * inv * 0.5 + 0.5, nz * inv * 0.5 + 0.5], axis=-1)
    return np.clip(rgb * 255.0 + 0.5, 0, 255).astype(np.uint8)


def _toroidal_splat_synthesis(
    sources: list[np.ndarray],
    weights: np.ndarray,
    radius: int,
    allow_rot90: bool,
    rng: np.random.Generator,
) -> np.ndarray:
    """Heitz-Neyret variance-preserving stochastic patch splatting on a 512x512 torus."""
    diam = radius * 2
    yy, xx = np.mgrid[0:diam, 0:diam].astype(np.float32)
    dx = (xx - (radius - 0.5)) / float(radius)
    dy = (yy - (radius - 0.5)) / float(radius)
    r = np.sqrt(dx * dx + dy * dy)
    mask = np.where(r < 1.0, 0.5 * (1.0 + np.cos(math.pi * np.clip(r, 0.0, 1.0))), 0.0).astype(np.float32)
    mask2 = mask * mask

    num = np.zeros((TILE_SIZE, TILE_SIZE, 3), dtype=np.float32)
    den2 = np.zeros((TILE_SIZE, TILE_SIZE), dtype=np.float32)

    step = max(32, int(round(radius * 0.85)))
    n_grid = max(6, int(round(TILE_SIZE / step)))
    spacing = TILE_SIZE / float(n_grid)
    probs = weights / weights.sum()

    for gy in range(n_grid):
        for gx in range(n_grid):
            cx = int(round((gx + 0.5 * (gy % 2) + rng.uniform(-0.28, 0.28)) * spacing)) % TILE_SIZE
            cy = int(round((gy + rng.uniform(-0.28, 0.28)) * spacing)) % TILE_SIZE

            src_idx = int(rng.choice(len(sources), p=probs))
            src = sources[src_idx]
            sh, sw, _ = src.shape

            if sh < diam or sw < diam:
                scale = max(diam / float(sh), diam / float(sw)) * 1.15
                nh = max(diam, int(math.ceil(sh * scale)))
                nw = max(diam, int(math.ceil(sw * scale)))
                y_lin = np.linspace(0, sh - 1, nh, dtype=np.float32)
                x_lin = np.linspace(0, sw - 1, nw, dtype=np.float32)
                y0 = np.floor(y_lin).astype(np.int32)
                x0 = np.floor(x_lin).astype(np.int32)
                y1 = np.minimum(y0 + 1, sh - 1)
                x1 = np.minimum(x0 + 1, sw - 1)
                ty = (y_lin - y0)[:, None, None]
                tx = (x_lin - x0)[None, :, None]
                top = src[y0][:, x0] * (1.0 - tx) + src[y0][:, x1] * tx
                bot = src[y1][:, x0] * (1.0 - tx) + src[y1][:, x1] * tx
                src = top * (1.0 - ty) + bot * ty
                sh, sw, _ = src.shape

            sy = int(rng.integers(0, max(1, sh - diam + 1)))
            sx = int(rng.integers(0, max(1, sw - diam + 1)))
            patch = src[sy : sy + diam, sx : sx + diam, :]

            if allow_rot90:
                k = int(rng.integers(0, 4))
                if k:
                    patch = np.rot90(patch, k=k, axes=(0, 1))
                if bool(rng.integers(0, 2)):
                    patch = patch[:, ::-1, :]
                if bool(rng.integers(0, 2)):
                    patch = patch[::-1, :, :]
            else:
                # Preserve directional furrow orientation: allow 180-degree rotation only.
                if bool(rng.integers(0, 2)):
                    patch = patch[::-1, ::-1, :]

            wsum = float(mask.sum())
            pmean = np.sum(patch * mask[:, :, None], axis=(0, 1)) / max(wsum, 1e-6)
            patch = patch - pmean[None, None, :]

            ys = (cy - radius + np.arange(diam)) % TILE_SIZE
            xs = (cx - radius + np.arange(diam)) % TILE_SIZE
            idx = np.ix_(ys, xs)
            num[idx] += patch * mask[:, :, None]
            den2[idx] += mask2

    return num / np.sqrt(np.maximum(den2, 1e-6))[:, :, None]


def synthesize_biome(samples_dir: Path, spec: BiomeSpec) -> tuple[np.ndarray, np.ndarray]:
    """Synthesize (RGBA8 detail+roughness, RGB8 tangent normal) for one biome."""
    sources = [_load_clean_hp_crop(samples_dir, c) for c in spec.crops]
    weights = np.array([c.weight for c in spec.crops], dtype=np.float64)
    rng = np.random.default_rng(spec.seed)

    torus = _toroidal_splat_synthesis(
        sources=sources,
        weights=weights,
        radius=spec.splat_radius,
        allow_rot90=spec.allow_rot90,
        rng=rng,
    )

    # Periodic FFT high-pass guarantees strict DC neutrality and removes macro blobs > ~45 px.
    hp = _fft_highpass_periodic(torus, cutoff_cycles=spec.hp_cutoff_cycles)

    # Subtle luminance anti-aliasing + stronger chroma denoising removes JPEG 4:2:0 color speckle.
    luma = 0.299 * hp[:, :, 0] + 0.587 * hp[:, :, 1] + 0.114 * hp[:, :, 2]
    chroma = hp - luma[:, :, None]
    luma = _fft_gaussian_lowpass(luma, sigma_px=0.50)
    chroma = _fft_gaussian_lowpass(chroma, sigma_px=1.80)

    luma_std = float(luma.std())
    scale = spec.target_luma_std / max(luma_std, 1e-6)
    luma_scaled = luma * scale
    chroma_scaled = chroma * (scale * spec.chroma_scale)
    detail = 0.5 + luma_scaled[:, :, None] + chroma_scaled

    # Soft-clip outliers smoothly into [0.06, 0.94] and recenter exact mean to 0.5.
    detail = 0.5 + 0.44 * np.tanh((detail - 0.5) / 0.44)
    for ch in range(3):
        detail[:, :, ch] += 0.5 - float(detail[:, :, ch].mean())
    detail = np.clip(detail, 0.04, 0.96)

    # Micro-relief heightfield for tangent-space normal + roughness modulation.
    height = _fft_gaussian_lowpass(luma_scaled, sigma_px=spec.normal_blur_px)
    h_std = float(height.std())
    height_norm = height / (h_std * 3.0) if h_std > 1e-6 else np.zeros_like(height)

    rough = np.clip(spec.rough_base - height_norm * spec.rough_spread, 175.0 / 255.0, 248.0 / 255.0)

    rgba = np.empty((TILE_SIZE, TILE_SIZE, 4), dtype=np.uint8)
    rgba[:, :, :3] = np.clip(detail * 255.0 + 0.5, 0, 255).astype(np.uint8)
    rgba[:, :, 3] = np.clip(rough * 255.0 + 0.5, 175, 248).astype(np.uint8)

    normal_rgb = _normal_from_height(height_norm, strength=spec.normal_strength)
    return rgba, normal_rgb


def verify_textures(out_dir: Path) -> bool:
    """Self-test generated ground detail atlas against DC, energy, seam, roughness, normal contracts."""
    ok = True
    total_bytes = 0
    print(f"Verifying 8 biome ground-detail pairs in {out_dir}:")
    for spec in BIOME_SPECS:
        alb_path = out_dir / f"ground_detail_{spec.index}_{spec.name}.png"
        nrm_path = out_dir / f"ground_detail_{spec.index}_{spec.name}_normal.png"
        if not alb_path.exists() or not nrm_path.exists():
            print(f"  [FAIL] Missing files for {spec.index}_{spec.name}")
            ok = False
            continue
        total_bytes += alb_path.stat().st_size + nrm_path.stat().st_size

        alb = np.asarray(Image.open(alb_path).convert("RGBA"), dtype=np.float32) / 255.0
        nrm = np.asarray(Image.open(nrm_path).convert("RGB"), dtype=np.float32) / 255.0

        assert alb.shape == (TILE_SIZE, TILE_SIZE, 4), f"unexpected shape {alb.shape}"
        assert nrm.shape == (TILE_SIZE, TILE_SIZE, 3), f"unexpected shape {nrm.shape}"

        rgb = alb[:, :, :3]
        rough = alb[:, :, 3]
        mean_rgb = rgb.mean(axis=(0, 1))
        max_dc_err = float(np.max(np.abs(mean_rgb - 0.5)))
        std_rgb = float(rgb.std())

        # Toroidal wrap seam check: compare wrap-boundary gradient to interior 1-px gradient.
        seam_x = float(np.mean(np.abs(rgb[:, 0, :] - rgb[:, -1, :]))) * 255.0
        seam_y = float(np.mean(np.abs(rgb[0, :, :] - rgb[-1, :, :]))) * 255.0
        inner_x = float(np.mean(np.abs(rgb[:, 1:, :] - rgb[:, :-1, :]))) * 255.0
        inner_y = float(np.mean(np.abs(rgb[1:, :, :] - rgb[:-1, :, :]))) * 255.0
        seam_excess = max(seam_x - inner_x, seam_y - inner_y)

        # Smoothed (4 px) boundary continuity verifies zero step across the wrap edge.
        smooth = _fft_gaussian_lowpass(rgb, sigma_px=2.0)
        smooth_seam = max(
            float(np.mean(np.abs(smooth[:, 0, :] - smooth[:, -1, :]))) * 255.0,
            float(np.mean(np.abs(smooth[0, :, :] - smooth[-1, :, :]))) * 255.0,
        )

        rough_min_u8 = int(round(float(rough.min()) * 255.0))
        rough_max_u8 = int(round(float(rough.max()) * 255.0))

        nv = nrm * 2.0 - 1.0
        nlen = np.sqrt(np.sum(nv * nv, axis=-1))
        nlen_err = float(np.max(np.abs(nlen - 1.0)))
        nz_min = float(nv[:, :, 2].min())

        slice_ok = True
        reasons = []
        if max_dc_err >= 0.015:
            slice_ok = False
            reasons.append(f"DC err {max_dc_err:.4f} >= 0.015")
        if std_rgb < 0.04:
            slice_ok = False
            reasons.append(f"std {std_rgb:.4f} < 0.04")
        if seam_excess >= 4.0 or smooth_seam >= 4.0:
            slice_ok = False
            reasons.append(f"seam excess={seam_excess:.2f}/255 smooth_seam={smooth_seam:.2f}/255")
        if rough_min_u8 < 175 or rough_max_u8 > 248:
            slice_ok = False
            reasons.append(f"rough [{rough_min_u8},{rough_max_u8}] outside [175,248]")
        if nlen_err > 0.03 or nz_min <= 0.0:
            slice_ok = False
            reasons.append(f"normal err={nlen_err:.4f} nz_min={nz_min:.3f}")

        status = "PASS" if slice_ok else "FAIL"
        if not slice_ok:
            ok = False
        print(
            f"  [{status}] {spec.index}_{spec.name:23s} "
            f"mean=({mean_rgb[0]:.3f},{mean_rgb[1]:.3f},{mean_rgb[2]:.3f}) "
            f"std={std_rgb:.3f} seam_excess={seam_excess:+.2f}/255 "
            f"smooth_seam={smooth_seam:.2f}/255 rough=[{rough_min_u8},{rough_max_u8}] n_err={nlen_err:.4f}"
            + (f"  !! {', '.join(reasons)}" if reasons else "")
        )

    print(f"Total atlas PNG size: {total_bytes / (1024 * 1024):.2f} MiB ({len(BIOME_SPECS) * 2} files)")
    return ok


def write_tiled_montage(out_dir: Path, montage_path: Path, normals: bool = False) -> None:
    """Render a 4x2 grid of 2x2-tiled biome previews to verify zero seams or repetition."""
    cell = 512
    canvas = Image.new("RGB", (cell * 4, cell * 2), (24, 24, 24))
    draw = ImageDraw.Draw(canvas)
    for spec in BIOME_SPECS:
        suffix = "_normal.png" if normals else ".png"
        p = out_dir / f"ground_detail_{spec.index}_{spec.name}{suffix}"
        im = Image.open(p).convert("RGB").resize((cell // 2, cell // 2), Image.Resampling.LANCZOS)
        ox = (spec.index % 4) * cell
        oy = (spec.index // 4) * cell
        for ty in range(2):
            for tx in range(2):
                canvas.paste(im, (ox + tx * (cell // 2), oy + ty * (cell // 2)))
        draw.rectangle([ox, oy, ox + cell, oy + 20], fill=(0, 0, 0))
        label = f"{spec.index}: {spec.name}" + (" (normal)" if normals else " (2x2 tiled)")
        draw.text((ox + 6, oy + 4), label, fill=(255, 255, 255))
        draw.rectangle([ox, oy, ox + cell - 1, oy + cell - 1], outline=(220, 220, 80), width=1)
    montage_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(montage_path, optimize=True)
    print(f"Wrote montage: {montage_path}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples-dir", type=Path, default=DEFAULT_SAMPLES_DIR)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--dry-run", action="store_true", help="Validate inputs and print plan without writing PNGs.")
    parser.add_argument("--self-test", action="store_true", help="Verify generated PNGs in --out-dir.")
    parser.add_argument("--montage", type=Path, default=None, help="Optional path for 2x2 tiled visual check PNG.")
    parser.add_argument("--normal-montage", type=Path, default=None, help="Optional path for 2x2 tiled normal check PNG.")
    args = parser.parse_args()

    if args.self_test and not args.dry_run:
        return 0 if verify_textures(args.out_dir) else 1

    manifest_path = args.samples_dir / "manifest.json"
    if not manifest_path.exists():
        print(f"ERROR: manifest not found: {manifest_path}", file=sys.stderr)
        return 2
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    by_id = {s["id"]: s for s in manifest.get("samples", [])}

    used_ids: set[str] = set()
    for spec in BIOME_SPECS:
        for crop in spec.crops:
            if crop.sample_id not in by_id:
                print(f"ERROR: sample '{crop.sample_id}' missing from manifest", file=sys.stderr)
                return 2
            img_path = args.samples_dir / "images" / f"{crop.sample_id}.jpg"
            if not img_path.exists():
                print(f"ERROR: image missing: {img_path}", file=sys.stderr)
                return 2
            used_ids.add(crop.sample_id)

    if args.dry_run:
        print(f"Dry run OK: {len(BIOME_SPECS)} biomes from {len(used_ids)} verified aerial samples.")
        for spec in BIOME_SPECS:
            srcs = sorted({c.sample_id for c in spec.crops})
            print(f"  {spec.index}: {spec.name:23s} <- {', '.join(srcs)}")
        return 0

    args.out_dir.mkdir(parents=True, exist_ok=True)
    for spec in BIOME_SPECS:
        rgba, normal_rgb = synthesize_biome(args.samples_dir, spec)
        alb_path = args.out_dir / f"ground_detail_{spec.index}_{spec.name}.png"
        nrm_path = args.out_dir / f"ground_detail_{spec.index}_{spec.name}_normal.png"
        Image.fromarray(rgba, "RGBA").save(alb_path, optimize=True)
        Image.fromarray(normal_rgb, "RGB").save(nrm_path, optimize=True)
        print(
            f"Built {alb_path.name} ({alb_path.stat().st_size / 1024:.0f} KiB) & "
            f"{nrm_path.name} ({nrm_path.stat().st_size / 1024:.0f} KiB)"
        )

    ok = verify_textures(args.out_dir)
    if args.montage is not None:
        write_tiled_montage(args.out_dir, args.montage, normals=False)
    if args.normal_montage is not None:
        write_tiled_montage(args.out_dir, args.normal_montage, normals=True)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
