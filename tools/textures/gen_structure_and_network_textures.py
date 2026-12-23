#!/usr/bin/env python3
"""Generate seamless procedural PBR texture atlases for structures and networks.

Original project-authored procedural asset generator (ADR-0015 / ADR-0025 / Spec 0043;
see tools/textures/LICENSE and game/assets/structures/textures/LICENSE).

Outputs (512x512 toroidally seamless PNGs under game/assets/structures/textures/):
  12 Structure slices (struct_0..11, ADR-0025 + ADR-0043):
    0: plaster, 1: brick, 2: stone, 3: timber,
    4: clay_tile, 5: slate, 6: corrugated, 7: concrete,
    8: zinc, 9: tar_gravel, 10: beavertail, 11: stucco
  4 Network slices (net_0..3):
    0: tarmac, 1: gravel, 2: ballast, 3: masonry

Each <name>.png is RGBA8 (RGB = calibrated tintable albedo detail around ~0.78-0.86
mean so regional palette tints multiply cleanly without clipping; A = roughness).
Each <name>_normal.png is RGB8 (OpenGL tangent-space normal from periodic Sobel).

Usage:
  python3 tools/textures/gen_structure_and_network_textures.py
  python3 tools/textures/gen_structure_and_network_textures.py --self-test
"""

from __future__ import annotations

import argparse
import hashlib
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "game" / "assets" / "structures" / "textures"
TILE_SIZE = 512

STRUCT_NAMES = (
    "struct_0_plaster",
    "struct_1_brick",
    "struct_2_stone",
    "struct_3_timber",
    "struct_4_clay_tile",
    "struct_5_slate",
    "struct_6_corrugated",
    "struct_7_concrete",
    "struct_8_zinc",
    "struct_9_tar_gravel",
    "struct_10_beavertail",
    "struct_11_stucco",
)

NET_NAMES = (
    "net_0_tarmac",
    "net_1_gravel",
    "net_2_ballast",
    "net_3_masonry",
)


def periodic_fft_noise(
    size: int, freq_x: float, freq_y: float, rng: np.random.Generator,
    angle_deg: float = 0.0,
) -> np.ndarray:
    """Tileable anisotropic band-limited noise via FFT in [0, 1]."""
    white = rng.standard_normal((size, size))
    spec = np.fft.fft2(white)
    fx = np.fft.fftfreq(size) * size
    fy = np.fft.fftfreq(size) * size
    gx, gy = np.meshgrid(fx, fy)
    if angle_deg != 0.0:
        c = math.cos(math.radians(angle_deg))
        s = math.sin(math.radians(angle_deg))
        rx = gx * c - gy * s
        ry = gx * s + gy * c
    else:
        rx, ry = gx, gy
    sx = max(1.0, freq_x)
    sy = max(1.0, freq_y)
    r2 = (rx / sx) ** 2 + (ry / sy) ** 2
    kernel = np.exp(-0.5 * r2) * np.sqrt(np.maximum(0.0, 1.0 - np.exp(-3.0 * r2)))
    out = np.real(np.fft.ifft2(spec * kernel)).astype(np.float32)
    out -= out.mean()
    std = float(out.std())
    if std > 1e-8:
        out /= std * 2.4
    return np.clip(out * 0.5 + 0.5, 0.0, 1.0)


def periodic_fbm(
    size: int, base_fx: float, base_fy: float, octaves: int,
    lacunarity: float, gain: float, rng: np.random.Generator,
    angle_deg: float = 0.0,
) -> np.ndarray:
    """Multi-octave periodic FBM in [0, 1]."""
    acc = np.zeros((size, size), dtype=np.float32)
    amp = 1.0
    norm = 0.0
    fx, fy = base_fx, base_fy
    for _ in range(octaves):
        acc += periodic_fft_noise(size, fx, fy, rng, angle_deg=angle_deg) * amp
        norm += amp
        fx *= lacunarity
        fy *= lacunarity
        amp *= gain
    acc /= max(norm, 1e-8)
    lo, hi = np.percentile(acc, [0.5, 99.5])
    return np.clip((acc - lo) / max(hi - lo, 1e-6), 0.0, 1.0)


def normal_from_height(height: np.ndarray, strength: float) -> np.ndarray:
    """Periodic Sobel tangent-space OpenGL normal map (RGB uint8) from float32 height."""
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


def hash_2d(ix: np.ndarray, iy: np.ndarray, seed: int) -> np.ndarray:
    """Deterministic uint32 hash over periodic integer grid coordinates -> [0, 1]."""
    h = (ix.astype(np.uint64) * np.uint64(0x9E3779B97F4A7C15)) ^ (
        iy.astype(np.uint64) * np.uint64(0xBF58476D1CE4E5B9)
    ) ^ np.uint64(seed)
    h = (h ^ (h >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
    h = (h ^ (h >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
    h = h ^ (h >> np.uint64(31))
    return ((h & np.uint64(0xFFFFFF)).astype(np.float32)) / float(0xFFFFFF)


def smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - edge0) / max(edge1 - edge0, 1e-6), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def calibrate_albedo(rgb: np.ndarray, target_mean: float = 0.80) -> np.ndarray:
    """Scale RGB detail cleanly around target_mean so regional tints stay balanced."""
    cur = float(rgb.mean())
    if cur > 1e-4:
        rgb = rgb * (target_mean / cur)
    return np.clip(rgb, 0.22, 0.98)


def save_pbr_pair(
    out_dir: Path, name: str, rgb: np.ndarray, rough: np.ndarray,
    height: np.ndarray, normal_strength: float,
) -> None:
    rgba = np.empty((rgb.shape[0], rgb.shape[1], 4), dtype=np.uint8)
    rgba[..., :3] = np.clip(rgb * 255.0 + 0.5, 0, 255).astype(np.uint8)
    rgba[..., 3] = np.clip(rough * 255.0 + 0.5, 0, 255).astype(np.uint8)
    Image.fromarray(rgba, mode="RGBA").save(out_dir / f"{name}.png", optimize=True)
    nrm = normal_from_height(height.astype(np.float32), normal_strength)
    Image.fromarray(nrm, mode="RGB").save(out_dir / f"{name}_normal.png", optimize=True)


def gen_plaster(size: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    rng = np.random.default_rng(194401)
    broad = periodic_fbm(size, 4.0, 4.0, 4, 2.0, 0.55, rng)
    trowel = periodic_fbm(size, 14.0, 10.0, 3, 2.1, 0.52, rng, angle_deg=24.0)
    fine = periodic_fbm(size, 36.0, 36.0, 3, 2.0, 0.5, rng)
    streak = periodic_fbm(size, 10.0, 2.0, 3, 2.0, 0.55, rng)

    height = 0.42 * broad + 0.36 * trowel + 0.22 * fine
    lum = 0.80 + (broad - 0.5) * 0.14 + (trowel - 0.5) * 0.09 + (fine - 0.5) * 0.06
    lum *= 1.0 - 0.07 * smoothstep(0.60, 0.92, streak)
    rgb = np.stack([lum * 1.01, lum * 1.00, lum * 0.97], axis=-1)
    rough = np.clip(0.89 + (0.5 - trowel) * 0.07 + (fine - 0.5) * 0.05, 0.78, 0.96)
    return calibrate_albedo(rgb, 0.82), rough, height, 3.2


def gen_masonry_grid(
    size: int, cols: int, rows: int, mortar_u: float, mortar_v: float,
    seed: int, var_amp: float, tint_warm: tuple[float, float, float],
    rough_lo: float, rough_hi: float, normal_str: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    rng = np.random.default_rng(seed)
    v = (np.linspace(0.0, rows, size, endpoint=False, dtype=np.float32)[:, None] + 0.5) % rows
    row_idx = np.floor(v).astype(np.int64) % rows
    stagger = (row_idx % 2) * 0.5
    u = (np.linspace(0.0, cols, size, endpoint=False, dtype=np.float32)[None, :] + 0.5 + stagger) % cols
    col_idx = np.floor(u).astype(np.int64) % cols

    fu = u - np.floor(u)
    fv = v - np.floor(v)
    du = np.minimum(fu, 1.0 - fu)
    dv = np.minimum(fv, 1.0 - fv)

    stone_mask = smoothstep(mortar_u * 0.45, mortar_u * 1.15, du) * smoothstep(
        mortar_v * 0.45, mortar_v * 1.15, dv
    )
    block_rand = hash_2d(col_idx, row_idx, seed)
    block_hue = hash_2d(col_idx + 17, row_idx + 31, seed + 7)
    surf = periodic_fbm(size, 18.0, 18.0, 4, 2.0, 0.55, rng)
    grit = periodic_fbm(size, 42.0, 42.0, 2, 2.0, 0.5, rng)

    height = stone_mask * (0.58 + 0.22 * block_rand + 0.20 * surf) + (1.0 - stone_mask) * (0.20 * grit)
    stone_lum = 0.77 + (block_rand - 0.5) * var_amp + (surf - 0.5) * 0.14 + (grit - 0.5) * 0.06
    mortar_lum = 0.64 + (grit - 0.5) * 0.08
    lum = mortar_lum + (stone_lum - mortar_lum) * stone_mask

    warm_shift = 1.0 + (block_hue - 0.5) * 0.08
    r = lum * (tint_warm[0] * warm_shift)
    g = lum * tint_warm[1]
    b = lum * (tint_warm[2] / warm_shift)
    rgb = np.stack([r, g, b], axis=-1)
    rough = np.clip(rough_hi - (rough_hi - rough_lo) * stone_mask + (surf - 0.5) * 0.06, 0.68, 0.97)
    return calibrate_albedo(rgb, 0.79), rough, height, normal_str


def gen_timber(size: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    rng = np.random.default_rng(194403)
    cols = 12
    u = (np.linspace(0.0, cols, size, endpoint=False, dtype=np.float32)[None, :] + 0.5) % cols
    v = (np.linspace(0.0, 2.0, size, endpoint=False, dtype=np.float32)[:, None] + 0.5) % 2.0
    col_idx = np.floor(u).astype(np.int64) % cols
    row_idx = np.floor(v).astype(np.int64) % 2
    fu = u - np.floor(u)
    du = np.minimum(fu, 1.0 - fu)
    plank_seam = smoothstep(0.02, 0.08, du)
    plank_var = hash_2d(col_idx, row_idx, 194403)

    grain = periodic_fbm(size, 28.0, 3.0, 4, 2.1, 0.55, rng)
    knots = periodic_fbm(size, 8.0, 8.0, 3, 2.0, 0.5, rng)

    height = plank_seam * (0.45 + 0.35 * grain + 0.20 * knots)
    lum = 0.78 + (plank_var - 0.5) * 0.16 + (grain - 0.5) * 0.16 + (knots - 0.5) * 0.08
    lum *= 0.62 + 0.38 * plank_seam
    rgb = np.stack([lum * 1.04, lum * 1.00, lum * 0.94], axis=-1)
    rough = np.clip(0.88 + (0.5 - grain) * 0.08 + (1.0 - plank_seam) * 0.06, 0.76, 0.97)
    return calibrate_albedo(rgb, 0.79), rough, height, 4.5


def gen_clay_tile(size: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    rng = np.random.default_rng(194404)
    cols, rows = 24, 18
    u = (np.linspace(0.0, cols, size, endpoint=False, dtype=np.float32)[None, :] + 0.5) % cols
    v = (np.linspace(0.0, rows, size, endpoint=False, dtype=np.float32)[:, None] + 0.5) % rows
    col_idx = np.floor(u).astype(np.int64) % cols
    row_idx = np.floor(v).astype(np.int64) % rows
    fu = u - np.floor(u)
    fv = v - np.floor(v)

    scallop = 0.5 + 0.5 * np.cos(2.0 * math.pi * fu)
    lap = fv * 0.72 + smoothstep(0.0, 0.18, fv) * 0.28
    tile_var = hash_2d(col_idx, row_idx, 194404)
    moss = periodic_fbm(size, 5.0, 5.0, 4, 2.0, 0.55, rng)
    grit = periodic_fbm(size, 26.0, 26.0, 3, 2.0, 0.5, rng)

    height = 0.52 * scallop + 0.36 * lap + 0.12 * grit
    shadow_lip = 0.66 + 0.34 * smoothstep(0.0, 0.22, fv)
    lum = (0.78 + (tile_var - 0.5) * 0.22 + (scallop - 0.5) * 0.16 + (grit - 0.5) * 0.06) * shadow_lip
    moss_w = smoothstep(0.60, 0.88, moss) * 0.22
    rgb = np.stack([
        lum * (1.03 - 0.11 * moss_w),
        lum * (1.00 + 0.06 * moss_w),
        lum * (0.94 - 0.09 * moss_w),
    ], axis=-1)
    rough = np.clip(0.80 + (grit - 0.5) * 0.09 + moss_w * 0.15, 0.66, 0.95)
    return calibrate_albedo(rgb, 0.79), rough, height, 5.4


def gen_slate(size: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    rng = np.random.default_rng(194405)
    cols, rows = 16, 26
    v = (np.linspace(0.0, rows, size, endpoint=False, dtype=np.float32)[:, None] + 0.5) % rows
    row_idx = np.floor(v).astype(np.int64) % rows
    stagger = (row_idx % 2) * 0.5
    u = (np.linspace(0.0, cols, size, endpoint=False, dtype=np.float32)[None, :] + 0.5 + stagger) % cols
    col_idx = np.floor(u).astype(np.int64) % cols
    fu = u - np.floor(u)
    fv = v - np.floor(v)
    du = np.minimum(fu, 1.0 - fu)

    gap_u = smoothstep(0.025, 0.08, du)
    lap = 0.62 * fv + 0.38 * smoothstep(0.0, 0.16, fv)
    shingle_var = hash_2d(col_idx, row_idx, 194405)
    cleave = periodic_fbm(size, 24.0, 12.0, 4, 2.0, 0.52, rng)

    height = gap_u * (0.55 * lap + 0.25 * shingle_var + 0.20 * cleave)
    lip = 0.66 + 0.34 * smoothstep(0.0, 0.18, fv)
    lum = (0.78 + (shingle_var - 0.5) * 0.22 + (cleave - 0.5) * 0.11) * lip * (0.72 + 0.28 * gap_u)
    rgb = np.stack([lum * 0.96, lum * 0.99, lum * 1.05], axis=-1)
    rough = np.clip(0.71 + (cleave - 0.5) * 0.12 + (1.0 - gap_u) * 0.15, 0.54, 0.92)
    return calibrate_albedo(rgb, 0.80), rough, height, 5.0


def gen_corrugated(size: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    rng = np.random.default_rng(194406)
    u = np.linspace(0.0, 28.0, size, endpoint=False, dtype=np.float32)[None, :]
    v = np.linspace(0.0, 3.0, size, endpoint=False, dtype=np.float32)[:, None]
    fv = v - np.floor(v)
    wave = 0.5 + 0.5 * np.sin(2.0 * math.pi * u)
    seam_v = smoothstep(0.015, 0.06, np.minimum(fv, 1.0 - fv))
    rust = periodic_fbm(size, 6.0, 6.0, 4, 2.1, 0.56, rng)
    grain = periodic_fbm(size, 32.0, 32.0, 2, 2.0, 0.5, rng)

    height = 0.72 * wave + 0.16 * seam_v + 0.12 * grain
    rust_w = smoothstep(0.58, 0.86, rust)
    lum = (0.80 + (wave - 0.5) * 0.12 + (grain - 0.5) * 0.08) * (0.82 + 0.18 * seam_v)
    lum *= 1.0 - 0.16 * rust_w
    rgb = np.stack([
        lum * (1.00 + 0.10 * rust_w),
        lum * (1.00 - 0.02 * rust_w),
        lum * (1.01 - 0.12 * rust_w),
    ], axis=-1)
    rough = np.clip(0.64 + 0.24 * rust_w + (grain - 0.5) * 0.08, 0.52, 0.94)
    return calibrate_albedo(rgb, 0.81), rough, height, 5.4


def gen_concrete(size: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    rng = np.random.default_rng(194407)
    cols, rows = 4, 6
    u = np.linspace(0.0, cols, size, endpoint=False, dtype=np.float32)[None, :]
    v = np.linspace(0.0, rows, size, endpoint=False, dtype=np.float32)[:, None]
    du = np.minimum(u - np.floor(u), 1.0 - (u - np.floor(u)))
    dv = np.minimum(v - np.floor(v), 1.0 - (v - np.floor(v)))
    seam = smoothstep(0.01, 0.04, du) * smoothstep(0.01, 0.04, dv)

    mottle = periodic_fbm(size, 5.0, 5.0, 4, 2.0, 0.55, rng)
    agg = periodic_fbm(size, 34.0, 34.0, 3, 2.1, 0.52, rng)
    streak = periodic_fbm(size, 12.0, 2.5, 3, 2.0, 0.55, rng)

    height = seam * (0.45 + 0.25 * mottle + 0.30 * agg)
    lum = (0.80 + (mottle - 0.5) * 0.14 + (agg - 0.5) * 0.10) * (0.86 + 0.14 * seam)
    lum *= 1.0 - 0.09 * smoothstep(0.62, 0.92, streak)
    rgb = np.stack([lum * 1.00, lum * 1.00, lum * 0.99], axis=-1)
    rough = np.clip(0.88 + (agg - 0.5) * 0.08 + (1.0 - seam) * 0.06, 0.76, 0.97)
    return calibrate_albedo(rgb, 0.81), rough, height, 3.6


def gen_zinc(size: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """Parisian/European standing-seam zinc roof sheets with oxidized patina."""
    rng = np.random.default_rng(194408)
    cols, rows = 14, 4
    u = (np.linspace(0.0, cols, size, endpoint=False, dtype=np.float32)[None, :] + 0.5) % cols
    v = (np.linspace(0.0, rows, size, endpoint=False, dtype=np.float32)[:, None] + 0.5) % rows
    col_idx = np.floor(u).astype(np.int64) % cols
    row_idx = np.floor(v).astype(np.int64) % rows
    fu = u - np.floor(u)
    fv = v - np.floor(v)
    du = np.minimum(fu, 1.0 - fu)
    dv = np.minimum(fv, 1.0 - fv)

    batten = 1.0 - smoothstep(0.025, 0.085, du)
    lock_seam = 1.0 - smoothstep(0.012, 0.045, dv)
    sheet_var = hash_2d(col_idx, row_idx, 194408)
    patina = periodic_fbm(size, 6.0, 4.0, 4, 2.0, 0.55, rng)
    brush = periodic_fbm(size, 18.0, 4.0, 3, 2.0, 0.52, rng)

    height = 0.22 + 0.56 * batten + 0.14 * lock_seam + 0.08 * patina
    lum = (0.80 + (sheet_var - 0.5) * 0.14 + (patina - 0.5) * 0.14 + (brush - 0.5) * 0.06)
    lum *= 1.0 - 0.22 * batten - 0.12 * lock_seam
    rgb = np.stack([lum * 0.96, lum * 0.99, lum * 1.05], axis=-1)
    rough = np.clip(0.58 + (patina - 0.5) * 0.14 + 0.12 * batten, 0.46, 0.84)
    return calibrate_albedo(rgb, 0.81), rough, height, 5.2


def gen_tar_gravel(size: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """Built-up industrial/commercial flat roof: felt strips, tar seams, ballast gravel."""
    rng = np.random.default_rng(194409)
    rows = 6
    v = (np.linspace(0.0, rows, size, endpoint=False, dtype=np.float32)[:, None] + 0.5) % rows
    row_idx = np.floor(v).astype(np.int64) % rows
    fv = v - np.floor(v)
    dv = np.minimum(fv, 1.0 - fv)

    tar_seam = 1.0 - smoothstep(0.015, 0.055, dv)
    strip_var = hash_2d(np.zeros_like(row_idx), row_idx, 194409)
    stains = periodic_fbm(size, 4.0, 4.0, 4, 2.0, 0.58, rng)
    gravel = periodic_fbm(size, 38.0, 38.0, 3, 2.1, 0.56, rng)

    height = 0.28 * stains + 0.56 * gravel + 0.16 * tar_seam
    lum = 0.78 + (strip_var - 0.5) * 0.10 + (stains - 0.5) * 0.20 + (gravel - 0.5) * 0.16
    lum *= 1.0 - 0.26 * tar_seam
    rgb = np.stack([lum * 1.00, lum * 1.00, lum * 0.99], axis=-1)
    rough = np.clip(0.91 - 0.18 * tar_seam + (gravel - 0.5) * 0.07, 0.66, 0.98)
    return calibrate_albedo(rgb, 0.78), rough, height, 4.4


def gen_beavertail(size: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """Central European Biberschwanz (beaver-tail) rounded overlapping clay tiles."""
    rng = np.random.default_rng(194414)
    cols, rows = 22, 22
    v = (np.linspace(0.0, rows, size, endpoint=False, dtype=np.float32)[:, None] + 0.5) % rows
    row_idx = np.floor(v).astype(np.int64) % rows
    stagger = (row_idx % 2) * 0.5
    u = (np.linspace(0.0, cols, size, endpoint=False, dtype=np.float32)[None, :] + 0.5 + stagger) % cols
    col_idx = np.floor(u).astype(np.int64) % cols
    fu = u - np.floor(u)
    fv = v - np.floor(v)

    arch = np.sqrt(np.clip(1.0 - (2.0 * fu - 1.0) ** 2, 0.0, 1.0))
    lip_edge = fv - 0.28 * arch
    lip_mask = smoothstep(-0.04, 0.14, lip_edge)
    du = np.minimum(fu, 1.0 - fu)
    side_gap = smoothstep(0.02, 0.08, du)
    tile_var = hash_2d(col_idx, row_idx, 194414)
    hue_var = hash_2d(col_idx + 13, row_idx + 29, 194415)
    moss = periodic_fbm(size, 5.0, 5.0, 4, 2.0, 0.56, rng)
    grit = periodic_fbm(size, 28.0, 28.0, 2, 2.0, 0.5, rng)

    height = side_gap * (0.48 * lip_mask + 0.22 * arch + 0.18 * tile_var + 0.12 * grit)
    shadow = (0.64 + 0.36 * lip_mask) * (0.76 + 0.24 * side_gap)
    lum = (0.79 + (tile_var - 0.5) * 0.24 + (grit - 0.5) * 0.07) * shadow
    moss_w = smoothstep(0.62, 0.88, moss) * 0.20
    warm = 1.0 + (hue_var - 0.5) * 0.09
    rgb = np.stack([
        lum * (1.03 * warm - 0.10 * moss_w),
        lum * (1.00 + 0.05 * moss_w),
        lum * (0.94 / warm - 0.08 * moss_w),
    ], axis=-1)
    rough = np.clip(0.81 + (grit - 0.5) * 0.09 + moss_w * 0.14, 0.67, 0.96)
    return calibrate_albedo(rgb, 0.79), rough, height, 5.2


def gen_stucco(size: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """Urban coursed/rusticated render & baroque stucco with subtle horizontal bands."""
    rng = np.random.default_rng(194416)
    rows = 8
    v = (np.linspace(0.0, rows, size, endpoint=False, dtype=np.float32)[:, None] + 0.5) % rows
    dv = np.minimum(v - np.floor(v), 1.0 - (v - np.floor(v)))
    score = smoothstep(0.015, 0.055, dv)

    broad = periodic_fbm(size, 4.0, 4.0, 4, 2.0, 0.55, rng)
    grain = periodic_fbm(size, 24.0, 24.0, 3, 2.0, 0.52, rng)
    rain = periodic_fbm(size, 14.0, 2.2, 3, 2.0, 0.55, rng)

    height = (0.35 + 0.35 * broad + 0.30 * grain) * (0.78 + 0.22 * score)
    lum = (0.81 + (broad - 0.5) * 0.14 + (grain - 0.5) * 0.08) * (0.90 + 0.10 * score)
    lum *= 1.0 - 0.09 * smoothstep(0.58, 0.90, rain)
    rgb = np.stack([lum * 1.01, lum * 1.00, lum * 0.98], axis=-1)
    rough = np.clip(0.88 + (grain - 0.5) * 0.07 + (1.0 - score) * 0.05, 0.76, 0.96)
    return calibrate_albedo(rgb, 0.82), rough, height, 3.6


def gen_tarmac(size: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    rng = np.random.default_rng(194410)
    u = np.linspace(-1.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]
    track_l = np.exp(-((u + 0.38) / 0.17) ** 2)
    track_r = np.exp(-((u - 0.38) / 0.17) ** 2)
    tracks = np.clip(track_l + track_r, 0.0, 1.0)

    patch = periodic_fbm(size, 5.0, 4.0, 4, 2.0, 0.55, rng)
    agg = periodic_fbm(size, 44.0, 44.0, 3, 2.1, 0.55, rng)
    cracks_n = periodic_fbm(size, 10.0, 8.0, 4, 2.05, 0.55, rng)
    crack_mask = 1.0 - smoothstep(0.015, 0.055, np.abs(cracks_n - 0.5))

    height = 0.38 * patch + 0.52 * agg - 0.28 * crack_mask
    lum = 0.80 + (patch - 0.5) * 0.12 + (agg - 0.5) * 0.12 - 0.14 * tracks - 0.16 * crack_mask
    rgb = np.stack([lum * 0.99, lum * 1.00, lum * 1.02], axis=-1)
    rough = np.clip(0.90 - 0.16 * tracks + (agg - 0.5) * 0.07, 0.68, 0.96)
    return calibrate_albedo(rgb, 0.78), rough, height, 3.4


def gen_gravel(size: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    rng = np.random.default_rng(194411)
    u = np.linspace(-1.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]
    track_l = np.exp(-((u + 0.36) / 0.18) ** 2)
    track_r = np.exp(-((u - 0.36) / 0.18) ** 2)
    ruts = np.clip(track_l + track_r, 0.0, 1.0)

    soil = periodic_fbm(size, 6.0, 3.0, 4, 2.0, 0.55, rng)
    pebbles = periodic_fbm(size, 36.0, 36.0, 4, 2.0, 0.58, rng)

    height = 0.35 * soil + 0.55 * pebbles - 0.18 * ruts
    lum = 0.80 + (soil - 0.5) * 0.16 + (pebbles - 0.5) * 0.16 - 0.10 * ruts
    rgb = np.stack([lum * 1.04, lum * 1.00, lum * 0.92], axis=-1)
    rough = np.clip(0.92 - 0.06 * ruts + (pebbles - 0.5) * 0.06, 0.80, 0.98)
    return calibrate_albedo(rgb, 0.80), rough, height, 4.4


def gen_ballast(size: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    rng = np.random.default_rng(194412)
    coarse = periodic_fbm(size, 18.0, 14.0, 4, 2.0, 0.58, rng)
    stones = periodic_fbm(size, 46.0, 46.0, 3, 2.1, 0.56, rng)

    height = 0.40 * coarse + 0.60 * stones
    lum = 0.78 + (coarse - 0.5) * 0.18 + (stones - 0.5) * 0.20
    rgb = np.stack([lum * 1.01, lum * 1.00, lum * 0.98], axis=-1)
    rough = np.clip(0.92 + (stones - 0.5) * 0.08, 0.82, 0.98)
    return calibrate_albedo(rgb, 0.78), rough, height, 5.2


def generate_all(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    recipes = (
        ("struct_0_plaster", gen_plaster(TILE_SIZE)),
        ("struct_1_brick", gen_masonry_grid(
            TILE_SIZE, cols=20, rows=40, mortar_u=0.06, mortar_v=0.12, seed=194401,
            var_amp=0.24, tint_warm=(1.04, 0.99, 0.93), rough_lo=0.83, rough_hi=0.95, normal_str=4.8)),
        ("struct_2_stone", gen_masonry_grid(
            TILE_SIZE, cols=8, rows=14, mortar_u=0.045, mortar_v=0.08, seed=194402,
            var_amp=0.22, tint_warm=(1.01, 1.00, 0.98), rough_lo=0.81, rough_hi=0.94, normal_str=5.0)),
        ("struct_3_timber", gen_timber(TILE_SIZE)),
        ("struct_4_clay_tile", gen_clay_tile(TILE_SIZE)),
        ("struct_5_slate", gen_slate(TILE_SIZE)),
        ("struct_6_corrugated", gen_corrugated(TILE_SIZE)),
        ("struct_7_concrete", gen_concrete(TILE_SIZE)),
        ("struct_8_zinc", gen_zinc(TILE_SIZE)),
        ("struct_9_tar_gravel", gen_tar_gravel(TILE_SIZE)),
        ("struct_10_beavertail", gen_beavertail(TILE_SIZE)),
        ("struct_11_stucco", gen_stucco(TILE_SIZE)),
        ("net_0_tarmac", gen_tarmac(TILE_SIZE)),
        ("net_1_gravel", gen_gravel(TILE_SIZE)),
        ("net_2_ballast", gen_ballast(TILE_SIZE)),
        ("net_3_masonry", gen_masonry_grid(
            TILE_SIZE, cols=5, rows=9, mortar_u=0.045, mortar_v=0.08, seed=194413,
            var_amp=0.22, tint_warm=(1.01, 1.00, 0.97), rough_lo=0.84, rough_hi=0.95, normal_str=5.2)),
    )
    for name, (rgb, rough, height, nrm_str) in recipes:
        save_pbr_pair(out_dir, name, rgb, rough, height, nrm_str)
        print(f"wrote {name}.png (+ _normal.png)")


def self_test(out_dir: Path) -> bool:
    all_names = STRUCT_NAMES + NET_NAMES
    ok = True
    for name in all_names:
        alb_path = out_dir / f"{name}.png"
        nrm_path = out_dir / f"{name}_normal.png"
        if not alb_path.is_file() or not nrm_path.is_file():
            print(f"FAIL {name}: missing files")
            return False
        alb_img = Image.open(alb_path)
        nrm_img = Image.open(nrm_path)
        if alb_img.size != (TILE_SIZE, TILE_SIZE) or alb_img.mode != "RGBA":
            print(f"FAIL {name}: albedo size/mode {alb_img.size}/{alb_img.mode}")
            ok = False
        if nrm_img.size != (TILE_SIZE, TILE_SIZE) or nrm_img.mode != "RGB":
            print(f"FAIL {name}: normal size/mode {nrm_img.size}/{nrm_img.mode}")
            ok = False

        alb = np.asarray(alb_img, dtype=np.float32) / 255.0
        nrm = np.asarray(nrm_img, dtype=np.float32) / 255.0
        rgb_mean = float(alb[..., :3].mean())
        rough_min = float(alb[..., 3].min())
        rough_max = float(alb[..., 3].max())
        nz_mean = float(nrm[..., 2].mean()) * 2.0 - 1.0

        # Toroidal wrap continuity check (opposite-edge delta vs interior neighbor delta).
        h_seam = float(np.abs(alb[:, 0, :3] - alb[:, -1, :3]).mean())
        h_int = float(np.abs(alb[:, 1, :3] - alb[:, 0, :3]).mean())
        v_seam = float(np.abs(alb[0, :, :3] - alb[-1, :, :3]).mean())
        v_int = float(np.abs(alb[1, :, :3] - alb[0, :, :3]).mean())
        if not (0.65 <= rgb_mean <= 0.92) or rough_min < 0.45 or rough_max > 0.995 or nz_mean <= 0.65:
            print(
                f"FAIL {name}: stats mean={rgb_mean:.3f} rough=[{rough_min:.2f},{rough_max:.2f}] nz={nz_mean:.3f}"
            )
            ok = False
        if h_seam > max(h_int * 3.5, 0.055) or v_seam > max(v_int * 3.5, 0.055):
            print(f"FAIL {name}: seam discontinuity h={h_seam:.4f} (int={h_int:.4f}) v={v_seam:.4f} (int={v_int:.4f})")
            ok = False
        print(
            f"OK {name:20s} mean={rgb_mean:.3f} rough=[{rough_min:.2f},{rough_max:.2f}] "
            f"nz={nz_mean:.3f} seam=({h_seam:.4f}/{v_seam:.4f})"
        )

    # Determinism check on a representative pair.
    before_hash = hashlib.sha256((out_dir / "struct_1_brick.png").read_bytes()).hexdigest()
    generate_all(out_dir)
    after_hash = hashlib.sha256((out_dir / "struct_1_brick.png").read_bytes()).hexdigest()
    if before_hash != after_hash:
        print(f"FAIL determinism: {before_hash} != {after_hash}")
        ok = False
    else:
        print(f"OK determinism sha256={after_hash[:16]}...")
    return ok


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    generate_all(args.out_dir)
    if args.self_test and not self_test(args.out_dir):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
