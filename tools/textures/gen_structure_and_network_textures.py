#!/usr/bin/env python3
"""Generate seamless procedural PBR texture atlases for structures and networks.

Original project-authored procedural asset generator (ADR-0015 / ADR-0025 / Spec 0043;
see tools/textures/LICENSE and game/assets/structures/textures/LICENSE).

Outputs (512x512 toroidally seamless PNGs under game/assets/structures/textures/):
  12 Structure slices (struct_0..11, ADR-0025 + ADR-0043):
    0: plaster, 1: brick, 2: stone, 3: timber,
    4: clay_tile, 5: slate, 6: corrugated, 7: concrete,
    8: zinc, 9: tar_gravel, 10: beavertail, 11: stucco
  6 Network slices (net_0..5, Spec 0147):
    0: tarmac, 1: gravel, 2: ballast, 3: masonry, 4: paved, 5: dirt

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
    "net_4_paved",
    "net_5_dirt",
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


def periodic_highpass_grit(
    size: int, low_cut: float, high_cut: float, rng: np.random.Generator,
) -> np.ndarray:
    """Crisp periodic high-frequency mineral grain via radial FFT bandpass in [0, 1]."""
    white = rng.standard_normal((size, size))
    spec = np.fft.fft2(white)
    fx = np.fft.fftfreq(size) * size
    fy = np.fft.fftfreq(size) * size
    gx, gy = np.meshgrid(fx, fy)
    r = np.sqrt(gx * gx + gy * gy)
    hp = 1.0 - np.exp(-0.5 * (r / max(low_cut, 1.0)) ** 2)
    lp = np.exp(-0.5 * (r / max(high_cut, low_cut + 1.0)) ** 4)
    out = np.real(np.fft.ifft2(spec * (hp * lp))).astype(np.float32)
    out -= out.mean()
    std = float(out.std())
    if std > 1e-8:
        out /= std * 2.5
    return np.clip(out * 0.5 + 0.5, 0.0, 1.0)


def periodic_voronoi(
    size: int, nx: int, ny: int, seed: int,
    warp_u: np.ndarray | None = None,
    warp_v: np.ndarray | None = None,
    jitter: float = 0.76,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Toroidally periodic Voronoi/Worley cellular fields.

    Returns (f1, edge_dist, cell_id, local_x, local_y) where:
      - f1: Euclidean distance to nearest cell seed (cell units)
      - edge_dist: exact perpendicular distance to nearest Voronoi bisector
      - cell_id: deterministic per-cell hash in [0, 1]
      - local_x, local_y: vector from nearest cell seed to pixel (cell units)
    """
    u_base = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]
    v_base = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]
    u = ((u_base + warp_u) % 1.0) if warp_u is not None else np.broadcast_to(u_base, (size, size))
    v = ((v_base + warp_v) % 1.0) if warp_v is not None else np.broadcast_to(v_base, (size, size))

    gx = u * float(nx)
    gy = v * float(ny)
    ix = np.floor(gx).astype(np.int64)
    iy = np.floor(gy).astype(np.int64)
    fx = (gx - ix).astype(np.float32)
    fy = (gy - iy).astype(np.float32)
    pad = 0.5 * (1.0 - jitter)

    best_d2 = np.full((size, size), 1e9, dtype=np.float32)
    best_rx = np.zeros((size, size), dtype=np.float32)
    best_ry = np.zeros((size, size), dtype=np.float32)
    best_cx = np.zeros((size, size), dtype=np.int64)
    best_cy = np.zeros((size, size), dtype=np.int64)
    best_dx = np.zeros((size, size), dtype=np.int8)
    best_dy = np.zeros((size, size), dtype=np.int8)

    neighbors: list[tuple[int, int, np.ndarray, np.ndarray]] = []
    for dy in (-1, 0, 1):
        ncy = (iy + dy) % ny
        for dx in (-1, 0, 1):
            ncx = (ix + dx) % nx
            jx = pad + jitter * hash_2d(ncx, ncy, seed)
            jy = pad + jitter * hash_2d(ncx, ncy, seed + 101)
            rx = (dx + jx) - fx
            ry = (dy + jy) - fy
            d2 = rx * rx + ry * ry
            neighbors.append((dx, dy, rx, ry))
            mask = d2 < best_d2
            best_d2 = np.where(mask, d2, best_d2)
            best_rx = np.where(mask, rx, best_rx)
            best_ry = np.where(mask, ry, best_ry)
            best_cx = np.where(mask, ncx, best_cx)
            best_cy = np.where(mask, ncy, best_cy)
            best_dx = np.where(mask, np.int8(dx), best_dx)
            best_dy = np.where(mask, np.int8(dy), best_dy)

    edge_dist = np.full((size, size), 1e9, dtype=np.float32)
    for dx, dy, rx, ry in neighbors:
        not_self = (best_dx != dx) | (best_dy != dy)
        diff_x = rx - best_rx
        diff_y = ry - best_ry
        diff_len = np.sqrt(np.maximum(diff_x * diff_x + diff_y * diff_y, 1e-10))
        mid_x = 0.5 * (best_rx + rx)
        mid_y = 0.5 * (best_ry + ry)
        d_edge = (mid_x * diff_x + mid_y * diff_y) / diff_len
        edge_dist = np.where(not_self & (d_edge < edge_dist), d_edge, edge_dist)

    f1 = np.sqrt(np.maximum(best_d2, 0.0))
    cell_id = hash_2d(best_cx, best_cy, seed + 307)
    return f1, np.maximum(edge_dist, 0.0), cell_id, -best_rx, -best_ry


def periodic_pebbles(
    size: int, nx: int, ny: int, seed: int,
    keep_prob: float | np.ndarray,
    rad_min: float = 0.26, rad_max: float = 0.48,
    warp_u: np.ndarray | None = None,
    warp_v: np.ndarray | None = None,
    angularity: float = 2.4,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Toroidally periodic Z-buffered overlapping angular rock chips / pebbles.

    Unlike Voronoi edge borders, each pebble is an individual rotated oblong/faceted
    stone chip that overlaps its neighbors cleanly without creating a mosaic crack web.
    Returns (height, coverage, stone_lum, stone_hue, contact_ao).
    """
    u_base = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]
    v_base = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]
    u = ((u_base + warp_u) % 1.0) if warp_u is not None else np.broadcast_to(u_base, (size, size))
    v = ((v_base + warp_v) % 1.0) if warp_v is not None else np.broadcast_to(v_base, (size, size))

    gx = u * float(nx)
    gy = v * float(ny)
    ix = np.floor(gx).astype(np.int64)
    iy = np.floor(gy).astype(np.int64)
    fx = (gx - ix).astype(np.float32)
    fy = (gy - iy).astype(np.float32)

    best_h = np.zeros((size, size), dtype=np.float32)
    best_cov = np.zeros((size, size), dtype=np.float32)
    best_lum = np.full((size, size), 0.5, dtype=np.float32)
    best_hue = np.full((size, size), 0.5, dtype=np.float32)
    ao_acc = np.zeros((size, size), dtype=np.float32)

    for dy in (-1, 0, 1):
        ncy = (iy + dy) % ny
        for dx in (-1, 0, 1):
            ncx = (ix + dx) % nx
            h_keep = hash_2d(ncx, ncy, seed + 13)
            active = h_keep < keep_prob

            jx = 0.14 + 0.72 * hash_2d(ncx, ncy, seed + 29)
            jy = 0.14 + 0.72 * hash_2d(ncx, ncy, seed + 53)
            rx = fx - (dx + jx)
            ry = fy - (dy + jy)

            ang = hash_2d(ncx, ncy, seed + 79) * (2.0 * math.pi)
            ca = np.cos(ang)
            sa = np.sin(ang)
            sx = rx * ca + ry * sa
            sy = -rx * sa + ry * ca

            rad = rad_min + (rad_max - rad_min) * hash_2d(ncx, ncy, seed + 113)
            aspect = 0.62 + 0.56 * hash_2d(ncx, ncy, seed + 149)
            ax = rad * np.sqrt(aspect)
            ay = rad / np.sqrt(aspect)

            nx_s = np.abs(sx) / np.maximum(ax, 1e-4)
            ny_s = np.abs(sy) / np.maximum(ay, 1e-4)
            r_norm = np.power(np.power(nx_s, angularity) + np.power(ny_s, angularity), 1.0 / angularity)

            cov = np.where(active, 1.0 - smoothstep(0.76, 1.04, r_norm), 0.0)
            # Contact shadow ring right outside each stone's perimeter.
            ring = np.where(active, (1.0 - smoothstep(0.95, 1.32, r_norm)) * (1.0 - cov * 0.75), 0.0)
            ao_acc = np.maximum(ao_acc, ring)

            # Random per-stone tilted rock facet height.
            s_elev = 0.52 + 0.48 * hash_2d(ncx, ncy, seed + 181)
            f_ang = hash_2d(ncx, ncy, seed + 211) * (2.0 * math.pi)
            facet = np.clip(0.74 + 0.34 * ((sx / np.maximum(ax, 1e-4)) * np.cos(f_ang)
                                           + (sy / np.maximum(ay, 1e-4)) * np.sin(f_ang)), 0.32, 1.12)
            crown = np.sqrt(np.clip(1.0 - 0.58 * r_norm * r_norm, 0.0, 1.0))
            s_h = cov * s_elev * (0.48 + 0.52 * crown) * facet

            s_lum = hash_2d(ncx, ncy, seed + 241)
            s_hue = hash_2d(ncx, ncy, seed + 277)

            wins = s_h > best_h
            best_h = np.where(wins, s_h, best_h)
            best_cov = np.where(wins, cov, best_cov)
            best_lum = np.where(wins, s_lum, best_lum)
            best_hue = np.where(wins, s_hue, best_hue)

    return best_h, best_cov, best_lum, best_hue, ao_acc


def gen_tarmac(size: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """Weathered WW2 European asphalt/tarmac with fine mineral aggregate and tar cracks."""
    rng = np.random.default_rng(194710)
    u = np.linspace(-1.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]
    v = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]

    # Subtle organic longitudinal modulation so tire polish tracks look worn, not extruded.
    track_mod = 0.86 + 0.28 * periodic_fbm(size, 2.0, 3.0, 3, 2.0, 0.5, rng)
    track_l = np.exp(-((u + 0.36) / 0.165) ** 2)
    track_r = np.exp(-((u - 0.36) / 0.165) ** 2)
    tracks = np.clip((track_l + track_r) * track_mod, 0.0, 1.0)

    # Multi-scale fine salt-and-pepper mineral asphalt aggregate (crushed basalt/quartz in bitumen).
    agg_coarse = periodic_fbm(size, 30.0, 30.0, 3, 2.0, 0.54, rng)
    agg_med = periodic_highpass_grit(size, 40.0, 130.0, rng)
    agg_fine = periodic_highpass_grit(size, 100.0, 220.0, rng)
    chip_h, chip_cov, chip_lum, _, _ = periodic_pebbles(
        size, 96, 96, seed=194711, keep_prob=0.88, rad_min=0.34, rad_max=0.52, angularity=2.2,
    )
    quartz = smoothstep(0.83, 0.96, agg_fine) * 0.12
    dark_pit = smoothstep(0.81, 0.95, 1.0 - agg_fine) * 0.10

    # Organic weathered resurfacing patches (staggered interior patches with rough feathered edges,
    # avoiding any visible Cartesian grid lines).
    edge_j = (periodic_fbm(size, 18.0, 18.0, 3, 2.0, 0.52, rng) - 0.5) * 0.035

    def soft_patch(u0: float, u1: float, v0: float, v1: float) -> tuple[np.ndarray, np.ndarray]:
        in_u = smoothstep(u0 - 0.015, u0 + 0.025, u + edge_j) * (1.0 - smoothstep(u1 - 0.025, u1 + 0.015, u + edge_j))
        in_v = smoothstep(v0 - 0.015, v0 + 0.025, v + edge_j) * (1.0 - smoothstep(v1 - 0.025, v1 + 0.015, v + edge_j))
        body = in_u * in_v
        border = body * (1.0 - body) * 4.0
        return body, border

    p1_body, p1_seam = soft_patch(-0.62, 0.06, 0.14, 0.52)
    p2_body, p2_seam = soft_patch(0.10, 0.68, 0.60, 0.88)
    patch_tone = -0.055 * p1_body + 0.042 * p2_body
    patch_seam = np.clip(p1_seam * 0.42 + p2_seam * 0.34, 0.0, 1.0)
    # Multi-scale 1-4 m weathered bitumen oxidation & traffic mottling (survives mip 2-4 at 90-220 m).
    broad_wear = periodic_fbm(size, 3.5, 2.5, 4, 2.0, 0.58, rng)
    med_mottle = periodic_fbm(size, 10.0, 8.0, 3, 2.05, 0.56, rng)
    oil_mod = 0.40 + 0.60 * periodic_fbm(size, 2.0, 4.0, 2, 2.0, 0.5, rng)
    oil_center = np.exp(-(u / 0.14) ** 2) * oil_mod * 0.045

    # Sparse rectilinear/angled hairline tar-sealed fatigue cracks (NOT marble contours!).
    crack_wu = (periodic_fbm(size, 14.0, 14.0, 3, 2.0, 0.55, rng) - 0.5) * 0.030
    crack_wv = (periodic_fbm(size, 14.0, 14.0, 3, 2.0, 0.55, rng) - 0.5) * 0.030
    _, c_edge1, _, _, _ = periodic_voronoi(
        size, 5, 7, seed=194713, warp_u=crack_wu, warp_v=crack_wv, jitter=0.55,
    )
    stress_zone = smoothstep(0.46, 0.72, periodic_fbm(size, 3.0, 3.0, 3, 2.0, 0.55, rng))
    primary_crack = (1.0 - smoothstep(0.008, 0.028, c_edge1)) * stress_zone
    _, c_edge2, _, _, _ = periodic_voronoi(
        size, 9, 13, seed=194714, warp_u=crack_wu * 0.65, warp_v=crack_wv * 0.65, jitter=0.60,
    )
    sub_zone = smoothstep(0.62, 0.82, periodic_fbm(size, 4.0, 4.0, 3, 2.0, 0.5, rng))
    secondary_crack = (1.0 - smoothstep(0.006, 0.021, c_edge2)) * sub_zone * 0.75
    # Subtle broken longitudinal centre construction joint near u = 0.
    joint_jitter = (periodic_fbm(size, 2.0, 12.0, 2, 2.0, 0.5, rng) - 0.5) * 0.012
    centre_joint = (1.0 - smoothstep(0.003, 0.011, np.abs(u + joint_jitter))) * (
        0.25 + 0.55 * smoothstep(0.32, 0.72, np.sin(2.0 * math.pi * v * 2.0 + 0.7) * 0.5 + 0.5)
    ) * 0.52
    tar_crack = np.clip(np.maximum(primary_crack, np.maximum(secondary_crack, centre_joint)), 0.0, 1.0)
    tar_seal = np.clip(np.maximum(tar_crack, patch_seam), 0.0, 1.0)

    # Height: crisp high-frequency stone grit + medium surface undulation, worn flatter in tire paths.
    grit_relief = 0.22 * agg_coarse + 0.30 * agg_med + 0.22 * agg_fine + 0.26 * chip_h
    wear_flatten = 1.0 - 0.28 * tracks
    height = (
        0.22 * broad_wear
        + 0.22 * med_mottle
        + 1.05 * grit_relief * wear_flatten
        + 0.08 * (p1_body - p2_body)
        - 0.36 * tar_crack
    )

    # Neutral-cool tintable albedo (~0.79 mean, [0.99, 1.00, 1.01]), rich 1-4 m aerial patchiness.
    lum = (
        0.840
        + (broad_wear - 0.5) * 0.145
        + (med_mottle - 0.5) * 0.115
        + (agg_coarse - 0.5) * 0.065
        + (agg_med - 0.5) * 0.125
        + (agg_fine - 0.5) * 0.110
        + (chip_lum - 0.5) * 0.085 * chip_cov
        + quartz
        - dark_pit
        + patch_tone
        - 0.112 * tracks
        - oil_center
        - 0.210 * tar_crack
        - 0.095 * patch_seam
    )
    rgb = np.stack([lum * 0.99, lum * 1.00, lum * 1.01], axis=-1)

    # Roughness: 0.68-0.92; tire-wear polish bands noticeably smoother (~0.68-0.76), mottled patches.
    rough = (
        0.875
        - 0.150 * tracks
        - 0.110 * tar_seal
        + (broad_wear - 0.5) * 0.065
        + (med_mottle - 0.5) * 0.055
        + (agg_med - 0.5) * 0.055
        - 0.040 * p1_body
        + 0.028 * p2_body
    )
    rough = np.clip(rough, 0.68, 0.92)
    return calibrate_albedo(rgb, 0.79), rough, height, 3.4


def gen_gravel(size: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """Crushed-stone / macadam gravel road with true-scale overlapping stone chips and wheel tracks."""
    rng = np.random.default_rng(194711)
    u = np.linspace(-1.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]

    # Longitudinal track modulation (strictly periodic in u and v).
    track_mod = 0.87 + 0.26 * periodic_fbm(size, 2.0, 3.0, 3, 2.0, 0.5, rng)
    track_l = np.exp(-((u + 0.36) / 0.155) ** 2)
    track_r = np.exp(-((u - 0.36) / 0.155) ** 2)
    tracks = np.clip((track_l + track_r) * track_mod, 0.0, 1.0)
    crown = np.exp(-(u / 0.19) ** 2)
    shoulders = smoothstep(0.66, 0.90, np.abs(u))
    loose_zone = np.clip(0.88 * crown + 0.95 * shoulders, 0.0, 1.0)

    # Subtle angular warp for chipped fracture outlines without forming Voronoi webs.
    warp_u = (periodic_fbm(size, 28.0, 28.0, 2, 2.0, 0.5, rng) - 0.5) * 0.006
    warp_v = (periodic_fbm(size, 28.0, 28.0, 2, 2.0, 0.5, rng) - 0.5) * 0.006

    # Medium-scale 0.5-3 m coarser aggregate drifts & dusty tonal patches (survive mip 2-4).
    drift_macro = periodic_fbm(size, 4.0, 3.0, 4, 2.0, 0.58, rng)
    drift_med = periodic_fbm(size, 11.0, 8.5, 3, 2.05, 0.56, rng)

    # Layer 1: Dense bed of small crushed macadam aggregate chips (~96x112).
    h_fine, cov_fine, lum_fine, hue_fine, ao_fine = periodic_pebbles(
        size, 96, 112, seed=194721, keep_prob=0.92, rad_min=0.36, rad_max=0.56,
        warp_u=warp_u * 0.6, warp_v=warp_v * 0.6, angularity=2.4,
    )
    # Layer 2: Medium crushed limestone/granite gravel stones (~58x70), denser in loose drifts.
    med_prob = np.clip(0.46 + 0.30 * loose_zone + 0.20 * (drift_med - 0.5) - 0.22 * tracks, 0.18, 0.88)
    h_med, cov_med, lum_med, hue_med, ao_med = periodic_pebbles(
        size, 58, 70, seed=194722, keep_prob=med_prob, rad_min=0.28, rad_max=0.47,
        warp_u=warp_u, warp_v=warp_v, angularity=2.3,
    )
    # Layer 3: Coarser loose aggregate stones (~36x44) concentrated along crown, shoulders & gravel drifts.
    coarse_prob = np.clip(0.10 + 0.28 * loose_zone + 0.22 * (drift_med - 0.45) - 0.08 * tracks, 0.03, 0.46)
    h_crs, cov_crs, lum_crs, hue_crs, ao_crs = periodic_pebbles(
        size, 36, 44, seed=194723, keep_prob=coarse_prob, rad_min=0.24, rad_max=0.42,
        warp_u=warp_u * 1.2, warp_v=warp_v * 1.2, angularity=2.2,
    )

    # Underlying compacted stone dust/screenings + faint longitudinal grading/wheel streaks.
    drag_streaks = periodic_fbm(size, 32.0, 4.0, 3, 2.0, 0.54, rng)
    grit_hi = periodic_highpass_grit(size, 55.0, 210.0, rng)

    # Z-composite stone layers for strong tactile granular normal relief (nz ~0.90).
    relief_scale = 1.0 - 0.26 * tracks + 0.24 * loose_zone + 0.22 * (drift_med - 0.5)
    peb_h = np.maximum(0.54 * h_fine, np.maximum(0.86 * h_med, 1.08 * h_crs))
    height = (
        0.22 * drift_macro
        + 0.24 * drift_med
        + 0.11 * drag_streaks * (0.35 + 0.65 * tracks)
        + 0.86 * peb_h * relief_scale
        + 0.24 * grit_hi
        + 0.12 * loose_zone
        - 0.16 * tracks
    )

    # Albedo: high-contrast pale limestone & cool grey granite chips + 0.5-3 m dusty/stony drifts.
    bed_lum = (
        0.785
        + (drift_macro - 0.5) * 0.165
        + (drift_med - 0.5) * 0.145
        + (drag_streaks - 0.5) * 0.075
        + (grit_hi - 0.5) * 0.155
    )
    fine_tone = 0.76 + (lum_fine - 0.5) * 0.30 + (h_fine - 0.45) * 0.15 + (drift_macro - 0.5) * 0.10
    med_tone = 0.80 + (lum_med - 0.5) * 0.34 + (h_med - 0.45) * 0.17 + (drift_macro - 0.5) * 0.09
    crs_tone = 0.84 + (lum_crs - 0.5) * 0.32 + (h_crs - 0.45) * 0.17 + (drift_macro - 0.5) * 0.08

    lum = bed_lum * (1.0 - 0.60 * cov_fine) + fine_tone * (0.60 * cov_fine)
    lum *= 1.0 - 0.16 * ao_fine
    lum = lum * (1.0 - 0.76 * cov_med) + med_tone * (0.76 * cov_med)
    lum *= 1.0 - 0.20 * ao_med
    lum = lum * (1.0 - 0.86 * cov_crs) + crs_tone * (0.86 * cov_crs)
    lum *= 1.0 - 0.22 * ao_crs
    # Brighter loose dry gravel ridge on crown/shoulders, noticeably darker compacted wheel tracks.
    lum += 0.075 * loose_zone - 0.108 * tracks

    # Subtle mineral chip hue variation (pale limestone vs cool grey granite), overall [1.01, 1.00, 0.98].
    chip_hue = (
        (hue_fine - 0.5) * 0.45
        + (hue_med - 0.5) * 0.42 * cov_med
        + (hue_crs - 0.5) * 0.38 * cov_crs
    )
    r = lum * (1.010 + 0.028 * chip_hue)
    g = lum * 1.000
    b = lum * (0.980 - 0.028 * chip_hue)
    rgb = np.stack([r, g, b], axis=-1)

    # Roughness: 0.85-0.98 (matte crushed stone; slightly tighter compacted wheel tracks).
    rough = (
        0.928
        - 0.052 * tracks
        + 0.030 * loose_zone
        + (drift_med - 0.5) * 0.045
        + (grit_hi - 0.5) * 0.04
        - 0.024 * cov_crs
    )
    rough = np.clip(rough, 0.85, 0.98)
    return calibrate_albedo(rgb, 0.813), rough, height, 5.0


def gen_paved(size: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """Authentic European stone setts / cobblestones (pave / Kopfsteinpflaster)."""
    rng = np.random.default_rng(194740)
    cols, rows = 20, 30

    u_norm = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]
    v_norm = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]

    # Subtle hand-laid course undulation + fine quarried stone edge irregularity (toroidal).
    # +0.5 vertical phase puts tile boundary mid-course instead of along a mortar joint.
    row_wave = (periodic_fbm(size, 4.0, 6.0, 2, 2.0, 0.5, rng) - 0.5) * 0.14
    edge_chip_v = (periodic_fbm(size, 36.0, 36.0, 2, 2.0, 0.5, rng) - 0.5) * 0.11
    edge_chip_u = (periodic_fbm(size, 36.0, 36.0, 2, 2.0, 0.5, rng) - 0.5) * 0.09

    v = (v_norm * float(rows) + 0.5 + row_wave + edge_chip_v) % float(rows)
    row_idx = np.floor(v).astype(np.int64) % rows
    fv = v - np.floor(v)

    # Stagger each course by ~0.5 stone plus a deterministic per-row jitter for authentic paving.
    row_stagger_hash = hash_2d(np.zeros_like(row_idx), row_idx, 194741)
    stagger = (row_idx % 2) * 0.5 + (row_stagger_hash - 0.5) * 0.24
    u = (u_norm * float(cols) + stagger + edge_chip_u) % float(cols)
    c0 = np.floor(u).astype(np.int64)

    # Variable per-stone width via periodic jittered vertical joints (max +-0.17 col, strictly ordered).
    def joint_pos(col_i: np.ndarray) -> np.ndarray:
        c_wrap = col_i % cols
        j = (hash_2d(c_wrap, row_idx, 194742) - 0.5) * 0.34
        return col_i.astype(np.float32) + j

    j_left0 = joint_pos(c0)
    j_right0 = joint_pos(c0 + 1)
    in_prev = u < j_left0
    in_next = u >= j_right0

    stone_c = np.where(in_prev, c0 - 1, np.where(in_next, c0 + 1, c0))
    col_idx = stone_c % cols
    stone_l = np.where(in_prev, joint_pos(c0 - 1), np.where(in_next, j_right0, j_left0))
    stone_r = np.where(in_prev, j_left0, np.where(in_next, joint_pos(c0 + 2), j_right0))

    stone_w = np.maximum(stone_r - stone_l, 0.45)
    fu = np.clip((u - stone_l) / stone_w, 0.0, 1.0)
    du_col = np.minimum(u - stone_l, stone_r - u)
    dv_row = np.minimum(fv, 1.0 - fv)

    # Per-stone physical pixel distances to joints for uniform mortar thickness & rounded corners.
    px_per_col = float(size) / float(cols)
    px_per_row = float(size) / float(rows)
    edge_x = du_col * px_per_col
    edge_y = dv_row * px_per_row

    # Slight per-stone gap/size jitter so setts sit organically in the sand bed.
    stone_fit = (hash_2d(col_idx, row_idx, 194743) - 0.5) * 0.55
    edge_x = np.maximum(edge_x + stone_fit, 0.0)
    edge_y = np.maximum(edge_y + stone_fit * 0.75, 0.0)

    # Rounded pillowed stone corners (exact inset distance from rounded rectangle).
    corner_r = 3.0
    in_corner = (edge_x < corner_r) & (edge_y < corner_r)
    corner_dist = corner_r - np.hypot(corner_r - edge_x, corner_r - edge_y)
    inset_px = np.where(in_corner, corner_dist, np.minimum(edge_x, edge_y))

    # Deeper, crisper recessed dark sand/mortar joints (~2.6 px gap) that survive mipmaps at 100-220 m.
    stone_mask = smoothstep(0.85, 2.25, inset_px)
    crown_bevel = smoothstep(0.95, 4.90, inset_px)
    dx_c = (2.0 * fu - 1.0)
    dy_c = (2.0 * fv - 1.0)
    dome = np.sqrt(np.clip(1.0 - 0.44 * (dx_c * dx_c + dy_c * dy_c), 0.15, 1.0))

    # Per-stone deterministic variation: height, tilt, strong luminance contrast, granite tint.
    stone_lum_r = hash_2d(col_idx, row_idx, 194744)
    stone_h_r = hash_2d(col_idx + 19, row_idx + 37, 194745)
    stone_hue_r = hash_2d(col_idx + 53, row_idx + 11, 194746)
    stone_tilt_x = (hash_2d(col_idx + 71, row_idx + 23, 194747) - 0.5) * 0.16
    stone_tilt_y = (hash_2d(col_idx + 89, row_idx + 41, 194748) - 0.5) * 0.16
    tilt = stone_tilt_x * dx_c + stone_tilt_y * dy_c

    # Medium-scale (3-8 stone cluster) weathered soot/dust mottling + fine granite face grain.
    cluster_soot = periodic_fbm(size, 4.5, 4.5, 3, 2.0, 0.56, rng)
    cluster_dust = periodic_fbm(size, 9.0, 9.0, 3, 2.0, 0.55, rng)
    stone_grain = periodic_fbm(size, 34.0, 34.0, 3, 2.0, 0.54, rng)
    micro_grit = periodic_highpass_grit(size, 64.0, 200.0, rng)
    mortar_sand = periodic_highpass_grit(size, 44.0, 175.0, rng)

    # Height: deep recessed joints (~0.06) vs raised rounded granite setts (~0.60-1.00).
    sett_height = (
        0.56
        + 0.28 * crown_bevel * dome
        + 0.14 * (stone_h_r - 0.5)
        + 0.09 * tilt
        + 0.06 * (stone_grain - 0.5)
        + 0.05 * (micro_grit - 0.5)
    )
    joint_height = 0.06 + 0.06 * mortar_sand
    height = joint_height + (sett_height - joint_height) * stone_mask

    # Albedo: strong per-stone value contrast (+-0.13) + 3-8 stone weathered cluster mottling
    # + deep crisp dark joints, calibrated to mean ~0.80 without blowing out highlights.
    stone_lum = (
        0.825
        + (stone_lum_r - 0.5) * 0.245
        + (cluster_soot - 0.5) * 0.115
        + (cluster_dust - 0.5) * 0.080
        + (crown_bevel - 0.65) * 0.080
        + (stone_grain - 0.5) * 0.090
        + (micro_grit - 0.5) * 0.060
    )
    joint_lum = 0.47 + (mortar_sand - 0.5) * 0.080 + (cluster_soot - 0.5) * 0.05
    lum = joint_lum + (stone_lum - joint_lum) * stone_mask

    # Subtle mineral tint per stone (cool granite / neutral / faint warm gneiss), neutral mean.
    hue_shift = (stone_hue_r - 0.5) * 0.046 * stone_mask
    rgb = np.stack([
        lum * (1.00 + hue_shift),
        lum * 1.00,
        lum * (1.00 - hue_shift),
    ], axis=-1)

    # Roughness: 0.64-0.92 (stone tops ~0.68-0.78, subtly polished on crowns & subtle wheel bands; joints ~0.90-0.94).
    u_signed = u_norm * 2.0 - 1.0
    wheel_polish = np.clip(
        np.exp(-((u_signed + 0.36) / 0.18) ** 2) + np.exp(-((u_signed - 0.36) / 0.18) ** 2),
        0.0, 1.0,
    )
    stone_rough = (
        0.745
        - 0.045 * crown_bevel
        - 0.035 * wheel_polish
        + (cluster_soot - 0.5) * 0.065
        + (stone_grain - 0.5) * 0.055
        + (stone_h_r - 0.5) * 0.04
    )
    joint_rough = 0.915 + (mortar_sand - 0.5) * 0.04
    rough = joint_rough + (stone_rough - joint_rough) * stone_mask
    rough = np.clip(rough, 0.64, 0.92)
    return calibrate_albedo(rgb, 0.810), rough, height, 5.4


def gen_dirt(size: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """Compacted earth / rural dirt road & farm track with twin ruts, clods, and embedded pebbles."""
    rng = np.random.default_rng(194750)
    u = np.linspace(-1.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]
    v = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]

    # Subtle periodic longitudinal wobble on wheel ruts so they look naturally worn by farm traffic.
    wobble = (
        0.024 * np.sin(2.0 * math.pi * v + 0.4)
        + 0.014 * np.sin(4.0 * math.pi * v + 1.9)
    )
    u_w = u + wobble
    rut_l = np.exp(-((u_w + 0.36) / 0.155) ** 2)
    rut_r = np.exp(-((u_w - 0.36) / 0.155) ** 2)
    rut_mod = 0.85 + 0.30 * periodic_fbm(size, 2.0, 4.0, 3, 2.0, 0.52, rng)
    ruts = np.clip((rut_l + rut_r) * rut_mod, 0.0, 1.0)

    # Raised loose earth shoulders & centre ridge pushed up beside the compacted wheel troughs.
    crown_ridge = np.exp(-(u_w / 0.18) ** 2)
    outer_berm = smoothstep(0.62, 0.88, np.abs(u))
    loose_soil = np.clip(0.88 * crown_ridge + 0.95 * outer_berm, 0.0, 1.0)

    # Organic crumbly soil clods (overlapping irregular earth crumbs, NO Voronoi mosaic lines!).
    clod_wu = (periodic_fbm(size, 18.0, 18.0, 2, 2.0, 0.5, rng) - 0.5) * 0.012
    clod_wv = (periodic_fbm(size, 18.0, 18.0, 2, 2.0, 0.5, rng) - 0.5) * 0.012
    clod_prob = np.clip(0.32 + 0.48 * loose_soil - 0.22 * ruts, 0.08, 0.82)
    clod_h, clod_cov, clod_lum, _, clod_ao = periodic_pebbles(
        size, 56, 68, seed=194751, keep_prob=clod_prob, rad_min=0.25, rad_max=0.48,
        warp_u=clod_wu, warp_v=clod_wv, angularity=2.0,
    )

    # Sparse small embedded fieldstones (~72x86, ~4-7 cm stones, recessed into soil with contact shadow).
    stone_prob = np.clip(0.055 + 0.085 * loose_soil - 0.040 * ruts, 0.015, 0.15)
    st_h, st_cov, st_lum, _, st_ao = periodic_pebbles(
        size, 72, 86, seed=194752, keep_prob=stone_prob, rad_min=0.22, rad_max=0.38,
        warp_u=clod_wu * 0.6, warp_v=clod_wv * 0.6, angularity=2.3,
    )

    # Broad 1-4 m soil moisture/compaction mottling, lumpy medium earth, soil grit, striations & rain-wash.
    broad_soil = periodic_fbm(size, 4.0, 2.5, 4, 2.0, 0.58, rng)
    clod_patch = periodic_fbm(size, 10.5, 8.5, 4, 2.05, 0.57, rng)
    med_earth = periodic_fbm(size, 20.0, 16.0, 3, 2.05, 0.56, rng)
    crumb_hi = periodic_highpass_grit(size, 34.0, 130.0, rng)
    fine_grit = periodic_highpass_grit(size, 78.0, 215.0, rng)
    striations = periodic_fbm(size, 42.0, 3.2, 3, 2.0, 0.55, rng)
    rain_wash = periodic_fbm(size, 26.0, 8.5, 3, 2.0, 0.54, rng, angle_deg=16.0)

    # Height: strong tactile earthy relief (nz ~0.91) — deep ruts, cloddy berms/crown, tire grooves, stones.
    height = (
        0.50
        + 0.24 * (broad_soil - 0.5)
        + 0.28 * (clod_patch - 0.5)
        + 0.42 * (med_earth - 0.5) * (1.0 - 0.35 * ruts + 0.28 * loose_soil)
        + 0.46 * clod_h * (1.0 - 0.45 * ruts + 0.38 * loose_soil)
        + 0.26 * (crumb_hi - 0.5)
        + 0.20 * (fine_grit - 0.5)
        + 0.24 * (striations - 0.5) * (0.25 + 0.75 * ruts)
        + 0.14 * (rain_wash - 0.5) * (0.25 + 0.75 * loose_soil)
        + 0.22 * loose_soil
        - 0.42 * ruts
        + 0.40 * st_h
    )

    # Albedo: rich 1-4 m cloddy soil mottling & crisp wheel ruts (mean ~0.78, [1.02, 1.00, 0.96]).
    soil_lum = (
        0.820
        + (broad_soil - 0.5) * 0.205
        + (clod_patch - 0.5) * 0.165
        + (med_earth - 0.5) * 0.135
        + (crumb_hi - 0.5) * 0.110
        + (fine_grit - 0.5) * 0.095
        + (striations - 0.5) * 0.095 * (0.30 + 0.70 * ruts)
        + (rain_wash - 0.5) * 0.065
        + 0.082 * loose_soil
        - 0.155 * ruts
    )
    clod_tone = soil_lum + (clod_lum - 0.5) * 0.17 + (clod_h - 0.4) * 0.10
    soil_lum = soil_lum * (1.0 - 0.56 * clod_cov) + clod_tone * (0.56 * clod_cov)
    soil_lum *= 1.0 - 0.15 * clod_ao

    # Dust-coated embedded fieldstones with subtle dark soil socket around perimeter.
    stone_lum = 0.86 + (st_lum - 0.5) * 0.16 + (st_h - 0.45) * 0.11
    lum = soil_lum * (1.0 - 0.22 * st_ao)
    lum = lum * (1.0 - 0.78 * st_cov) + stone_lum * (0.78 * st_cov)

    warm_scale = 1.0 - 0.65 * st_cov
    rgb = np.stack([
        lum * (1.00 + 0.020 * warm_scale),
        lum * 1.00,
        lum * (1.00 - 0.040 * warm_scale),
    ], axis=-1)

    # Roughness: 0.88-0.98 (very matte dry earth; subtly smoother compressed troughs in wheel ruts).
    rough = (
        0.942
        - 0.052 * ruts
        + 0.030 * loose_soil
        + (clod_patch - 0.5) * 0.035
        + (fine_grit - 0.5) * 0.04
        - 0.030 * st_cov
    )
    rough = np.clip(rough, 0.88, 0.98)
    return calibrate_albedo(rgb, 0.78), rough, height, 5.0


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
        ("net_4_paved", gen_paved(TILE_SIZE)),
        ("net_5_dirt", gen_dirt(TILE_SIZE)),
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

    # Determinism check across representative structure and network slices.
    check_names = ("struct_1_brick.png", "net_0_tarmac.png", "net_1_gravel.png", "net_4_paved.png", "net_5_dirt.png")
    before_hashes = {n: hashlib.sha256((out_dir / n).read_bytes()).hexdigest() for n in check_names}
    generate_all(out_dir)
    after_hashes = {n: hashlib.sha256((out_dir / n).read_bytes()).hexdigest() for n in check_names}
    if before_hashes != after_hashes:
        print(f"FAIL determinism: {before_hashes} != {after_hashes}")
        ok = False
    else:
        print(f"OK determinism ({len(check_names)} pairs) sha256={after_hashes['net_4_paved.png'][:16]}...")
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
