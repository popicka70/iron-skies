#!/usr/bin/env python3
"""Generate project-original seamless 1944 urban ground PBR textures (ADR-0015 / Spec 0045).

Outputs under game/assets/terrain/detail/:
  - ground_detail_8_urban_residential.png        (512x512 RGBA8: RGB = DC-neutral ~0.5 detail, A = roughness)
  - ground_detail_8_urban_residential_normal.png (512x512 RGB8:  tangent-space normal map)
  - ground_detail_9_urban_industrial.png         (512x512 RGBA8: RGB = DC-neutral ~0.5 detail, A = roughness)
  - ground_detail_9_urban_industrial_normal.png  (512x512 RGB8:  tangent-space normal map)

Usage:
  python3 tools/textures/gen_urban_ground_textures.py --self-test
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "game" / "assets" / "terrain" / "detail"
SIZE = 512


def _periodic_fft_noise(size: int, freq_x: float, freq_y: float, rng: np.random.Generator) -> np.ndarray:
    white = rng.standard_normal((size, size))
    spec = np.fft.fft2(white)
    fx = np.fft.fftfreq(size) * size
    fy = np.fft.fftfreq(size) * size
    gx, gy = np.meshgrid(fx, fy)
    r2 = (gx / max(1.0, freq_x)) ** 2 + (gy / max(1.0, freq_y)) ** 2
    kernel = np.exp(-0.5 * r2) * np.sqrt(np.maximum(0.0, 1.0 - np.exp(-3.0 * r2)))
    out = np.real(np.fft.ifft2(spec * kernel)).astype(np.float32)
    out -= out.mean()
    std = float(out.std())
    if std > 1e-8:
        out /= std * 2.4
    return np.clip(out * 0.5 + 0.5, 0.0, 1.0)


def _periodic_fbm(size: int, base_fx: float, base_fy: float, octaves: int, rng: np.random.Generator) -> np.ndarray:
    acc = np.zeros((size, size), dtype=np.float32)
    amp = 1.0
    norm = 0.0
    fx, fy = base_fx, base_fy
    for _ in range(octaves):
        acc += _periodic_fft_noise(size, fx, fy, rng) * amp
        norm += amp
        fx *= 2.05
        fy *= 2.05
        amp *= 0.52
    acc /= max(norm, 1e-8)
    lo, hi = np.percentile(acc, [0.5, 99.5])
    return np.clip((acc - lo) / max(hi - lo, 1e-6), 0.0, 1.0)


def _fft_highpass(arr: np.ndarray, cutoff_cycles: float) -> np.ndarray:
    fx = np.fft.fftfreq(SIZE) * SIZE
    fy = np.fft.fftfreq(SIZE) * SIZE
    gx, gy = np.meshgrid(fx, fy)
    r2 = (gx * gx + gy * gy) / max(1e-6, cutoff_cycles * cutoff_cycles)
    filt = (1.0 - np.exp(-r2)).astype(np.float32)
    out = np.empty_like(arr)
    for c in range(arr.shape[2]):
        out[:, :, c] = np.real(np.fft.ifft2(np.fft.fft2(arr[:, :, c]) * filt))
    return out


def _fft_lowpass(arr: np.ndarray, sigma_px: float) -> np.ndarray:
    fx = np.fft.fftfreq(SIZE)
    fy = np.fft.fftfreq(SIZE)
    gx, gy = np.meshgrid(fx, fy)
    filt = np.exp(-2.0 * (np.pi * sigma_px) ** 2 * (gx * gx + gy * gy)).astype(np.float32)
    if arr.ndim == 2:
        return np.real(np.fft.ifft2(np.fft.fft2(arr) * filt)).astype(np.float32)
    out = np.empty_like(arr)
    for c in range(arr.shape[2]):
        out[:, :, c] = np.real(np.fft.ifft2(np.fft.fft2(arr[:, :, c]) * filt))
    return out


def _normal_from_height(height: np.ndarray, strength: float) -> np.ndarray:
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


def _hash2(ix: np.ndarray, iy: np.ndarray, seed: int) -> np.ndarray:
    h = (ix.astype(np.uint64) * np.uint64(0x9E3779B97F4A7C15)) ^ (
        iy.astype(np.uint64) * np.uint64(0xBF58476D1CE4E5B9)
    ) ^ np.uint64(seed)
    h = (h ^ (h >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
    h = (h ^ (h >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
    h = h ^ (h >> np.uint64(31))
    return ((h & np.uint64(0xFFFFFF)).astype(np.float32)) / float(0xFFFFFF)


def _build_residential(rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """1944 European residential back-courtyards, stone lanes, garden plots, and brick walls."""
    u = np.arange(SIZE, dtype=np.float32) / SIZE
    v = np.arange(SIZE, dtype=np.float32) / SIZE
    uu, vv = np.meshgrid(u, v)

    # 8x8 periodic courtyard/garden parcel grid with jagged low stone/hedge plot dividers.
    warp_u = _periodic_fbm(SIZE, 4.0, 4.0, 2, rng) - 0.5
    warp_v = _periodic_fbm(SIZE, 4.0, 4.0, 2, rng) - 0.5
    gx = (uu * 8.0 + 0.5 + warp_u * 0.35) % 8.0
    gy = (vv * 8.0 + 0.5 + warp_v * 0.35) % 8.0
    ix = np.floor(gx).astype(np.int64) % 8
    iy = np.floor(gy).astype(np.int64) % 8
    fx = gx - np.floor(gx)
    fy = gy - np.floor(gy)

    plot_h = _hash2(ix, iy, 194480)
    wall_dist = np.minimum(np.minimum(fx, 1.0 - fx), np.minimum(fy, 1.0 - fy))
    wall_mask = np.clip((0.065 - wall_dist) / 0.03, 0.0, 1.0)

    # Cobble paving + weathered flagging pattern (32x32 fine stone blocks).
    cob_u = (uu * 32.0 + 0.25) % 32.0
    cob_v = (vv * 32.0 + 0.5) % 32.0
    row_i = np.floor(cob_v).astype(np.int64)
    col_shift = (row_i % 2) * 0.5
    cob_u_shifted = (cob_u + col_shift) % 32.0
    cob_fx = cob_u_shifted - np.floor(cob_u_shifted)
    cob_fy = cob_v - np.floor(cob_v)
    cob_edge = np.minimum(np.minimum(cob_fx, 1.0 - cob_fx), np.minimum(cob_fy, 1.0 - cob_fy))
    cob_mortar = np.clip((0.08 - cob_edge) / 0.05, 0.0, 1.0)
    cob_var = _hash2(np.floor(cob_u_shifted).astype(np.int64) % 32, row_i % 32, 194481)

    grain = _periodic_fbm(SIZE, 16.0, 16.0, 4, rng)
    is_garden = (plot_h > 0.58).astype(np.float32)

    paving_rgb = np.stack([
        0.54 + 0.14 * (cob_var - 0.5) - 0.16 * cob_mortar + 0.10 * (grain - 0.5),
        0.52 + 0.13 * (cob_var - 0.5) - 0.15 * cob_mortar + 0.10 * (grain - 0.5),
        0.49 + 0.12 * (cob_var - 0.5) - 0.14 * cob_mortar + 0.09 * (grain - 0.5),
    ], axis=-1)

    garden_rgb = np.stack([
        0.40 + 0.14 * (grain - 0.5),
        0.48 + 0.16 * (grain - 0.5),
        0.34 + 0.10 * (grain - 0.5),
    ], axis=-1)

    base = paving_rgb * (1.0 - is_garden[:, :, None]) + garden_rgb * is_garden[:, :, None]
    wall_col = np.array([0.36, 0.34, 0.31], dtype=np.float32)
    base = base * (1.0 - wall_mask[:, :, None] * 0.72) + wall_col * (wall_mask[:, :, None] * 0.72)

    rough = 0.78 + 0.08 * is_garden + 0.07 * cob_mortar - 0.05 * (grain - 0.5)
    height = 0.25 * (1.0 - cob_mortar) * (1.0 - is_garden) + 0.45 * wall_mask + 0.20 * grain
    return _finalize_detail_pair(base, rough, height, target_std=0.115, norm_strength=4.8)


def _build_industrial(rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """1944 industrial freight yards, concrete slabs, tarred macadam & cinder ballast."""
    u = np.arange(SIZE, dtype=np.float32) / SIZE
    v = np.arange(SIZE, dtype=np.float32) / SIZE
    uu, vv = np.meshgrid(u, v)

    slab_u = (uu * 16.0 + 0.5) % 16.0
    slab_v = (vv * 16.0 + 0.5) % 16.0
    ix = np.floor(slab_u).astype(np.int64) % 16
    iy = np.floor(slab_v).astype(np.int64) % 16
    fx = slab_u - np.floor(slab_u)
    fy = slab_v - np.floor(slab_v)

    slab_h = _hash2(ix, iy, 194490)
    joint_d = np.minimum(np.minimum(fx, 1.0 - fx), np.minimum(fy, 1.0 - fy))
    seam = np.clip((0.032 - joint_d) / 0.02, 0.0, 1.0)

    grit = _periodic_fbm(SIZE, 22.0, 22.0, 4, rng)
    soot = _periodic_fbm(SIZE, 5.0, 5.0, 3, rng)
    oil_stain = np.clip((soot - 0.56) * 2.1, 0.0, 1.0)

    base = np.stack([
        0.52 + 0.14 * (slab_h - 0.5) + 0.16 * (grit - 0.5) - 0.18 * oil_stain - 0.15 * seam,
        0.51 + 0.14 * (slab_h - 0.5) + 0.15 * (grit - 0.5) - 0.18 * oil_stain - 0.15 * seam,
        0.50 + 0.13 * (slab_h - 0.5) + 0.14 * (grit - 0.5) - 0.17 * oil_stain - 0.14 * seam,
    ], axis=-1)

    rough = 0.72 + 0.12 * grit - 0.08 * oil_stain + 0.08 * seam
    height = 0.55 * grit - 0.35 * seam + 0.12 * slab_h
    return _finalize_detail_pair(base, rough, height, target_std=0.118, norm_strength=4.5)


def _finalize_detail_pair(
    base: np.ndarray, rough: np.ndarray, height: np.ndarray, target_std: float, norm_strength: float
) -> tuple[np.ndarray, np.ndarray]:
    hp = _fft_highpass(base, cutoff_cycles=4.0)
    luma = 0.299 * hp[:, :, 0] + 0.587 * hp[:, :, 1] + 0.114 * hp[:, :, 2]
    chroma = hp - luma[:, :, None]
    luma_std = float(luma.std())
    scale = target_std / max(luma_std, 1e-6)
    detail = 0.5 + (luma * scale)[:, :, None] + chroma * (scale * 0.55)
    detail = 0.5 + 0.44 * np.tanh((detail - 0.5) / 0.44)
    for c in range(3):
        detail[:, :, c] += 0.5 - float(detail[:, :, c].mean())
    detail = np.clip(detail, 0.04, 0.96)

    h_hp = _fft_highpass(height[:, :, None], cutoff_cycles=3.5)[:, :, 0]
    h_smooth = _fft_lowpass(h_hp, sigma_px=0.65)
    h_std = float(h_smooth.std())
    h_norm = h_smooth / (h_std * 3.0) if h_std > 1e-6 else np.zeros_like(h_smooth)

    rgba = np.empty((SIZE, SIZE, 4), dtype=np.uint8)
    rgba[:, :, :3] = np.clip(detail * 255.0 + 0.5, 0, 255).astype(np.uint8)
    rgba[:, :, 3] = np.clip(np.clip(rough, 0.65, 0.96) * 255.0 + 0.5, 165, 246).astype(np.uint8)
    normal_rgb = _normal_from_height(h_norm, strength=norm_strength)
    return rgba, normal_rgb


def _self_test(out_dir: Path) -> int:
    names = ("8_urban_residential", "9_urban_industrial")
    for name in names:
        alb_p = out_dir / f"ground_detail_{name}.png"
        nrm_p = out_dir / f"ground_detail_{name}_normal.png"
        if not alb_p.is_file() or not nrm_p.is_file():
            print(f"FAIL: missing files for {name}")
            return 1
        alb = np.asarray(Image.open(alb_p).convert("RGBA"), dtype=np.float32) / 255.0
        nrm = np.asarray(Image.open(nrm_p).convert("RGB"), dtype=np.float32) / 255.0
        rgb = alb[:, :, :3]
        dc_err = float(np.max(np.abs(rgb.mean(axis=(0, 1)) - 0.5)))
        std = float(rgb.std())
        seam_x = float(np.mean(np.abs(rgb[:, 0, :] - rgb[:, -1, :]))) * 255.0
        seam_y = float(np.mean(np.abs(rgb[0, :, :] - rgb[-1, :, :]))) * 255.0
        inner_x = float(np.mean(np.abs(rgb[:, 1:, :] - rgb[:, :-1, :]))) * 255.0
        inner_y = float(np.mean(np.abs(rgb[1:, :, :] - rgb[:-1, :, :]))) * 255.0
        seam_excess = max(seam_x - inner_x, seam_y - inner_y)
        smooth = _fft_lowpass(rgb, sigma_px=2.0)
        smooth_seam = max(
            float(np.mean(np.abs(smooth[:, 0, :] - smooth[:, -1, :]))) * 255.0,
            float(np.mean(np.abs(smooth[0, :, :] - smooth[-1, :, :]))) * 255.0,
        )
        nv = nrm * 2.0 - 1.0
        nlen_err = float(np.max(np.abs(np.sqrt(np.sum(nv * nv, axis=-1)) - 1.0)))
        if dc_err >= 0.015 or not (0.06 <= std <= 0.22) or seam_excess >= 4.0 or smooth_seam >= 4.0 or nlen_err > 0.03:
            print(f"FAIL {name}: dc_err={dc_err:.4f} std={std:.3f} seam_excess={seam_excess:+.2f}/255 smooth_seam={smooth_seam:.2f}/255 nlen_err={nlen_err:.4f}")
            return 1
        print(f"OK ground_detail_{name}: dc_err={dc_err:.4f} std={std:.3f} seam_excess={seam_excess:+.2f}/255 smooth_seam={smooth_seam:.2f}/255 nlen_err={nlen_err:.4f}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    specs = (
        ("8_urban_residential", _build_residential(np.random.default_rng(194408))),
        ("9_urban_industrial", _build_industrial(np.random.default_rng(194409))),
    )
    for name, (rgba, nrm) in specs:
        Image.fromarray(rgba, mode="RGBA").save(OUT_DIR / f"ground_detail_{name}.png", optimize=True)
        Image.fromarray(nrm, mode="RGB").save(OUT_DIR / f"ground_detail_{name}_normal.png", optimize=True)

    return _self_test(OUT_DIR) if args.self_test else 0


if __name__ == "__main__":
    raise SystemExit(main())
