#!/usr/bin/env python3
"""Generate seamless procedural alpine rock & scree textures for terrain.gdshader.

Original project-authored procedural asset generator (ADR-0015 / LICENSE-ASSETS.md;
see tools/textures/LICENSE and game/assets/terrain/rock/LICENSE).

Outputs (linear data, tileable, deterministic):
  - game/assets/terrain/rock/rock_cliff_detail.png (1024x1024 RGBA):
      R = albedo modulation (mean ~0.52: lighter weathered faces, dark fissures)
      G = geological height (stepped bedding ledges + angular fractured crags)
      B = crack/gully cavity AO (0.08..1.0)
      A = roughness (0.72..0.98)
  - game/assets/terrain/rock/rock_cliff_normal.png (1024x1024 RGB):
      tangent-space normal map derived from the exact cliff heightfield
  - game/assets/terrain/rock/rock_scree_detail.png (512x512 RGBA):
      R = albedo modulation (mean ~0.52: unsorted angular rubble + debris chutes)
      G = rubble/boulder height
      B = inter-stone cavity AO
      A = roughness (0.82..0.99)
  - game/assets/terrain/rock/rock_scree_normal.png (512x512 RGB):
      tangent-space normal map derived from the scree heightfield
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "game" / "assets" / "terrain" / "rock"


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
    ridged: bool = False, angle_deg: float = 0.0,
) -> np.ndarray:
    """Multi-octave periodic FBM or Musgrave-style ridged multifractal in [0, 1]."""
    acc = np.zeros((size, size), dtype=np.float32)
    amp = 1.0
    norm = 0.0
    fx, fy = base_fx, base_fy
    weight = np.ones((size, size), dtype=np.float32)
    for _ in range(octaves):
        n = periodic_fft_noise(size, fx, fy, rng, angle_deg=angle_deg)
        if ridged:
            r = 1.0 - np.abs(n * 2.0 - 1.0)
            r = r * r * weight
            weight = np.clip(r * 1.8, 0.25, 1.0)
            acc += r * amp
        else:
            acc += n * amp
        norm += amp
        fx *= lacunarity
        fy *= lacunarity
        amp *= gain
    acc /= max(norm, 1e-8)
    lo, hi = np.percentile(acc, [0.5, 99.5])
    return np.clip((acc - lo) / max(hi - lo, 1e-6), 0.0, 1.0)


def warp_field(
    field: np.ndarray, du: np.ndarray, dv: np.ndarray, amp_u: float, amp_v: float
) -> np.ndarray:
    """Periodic bilinear domain warp."""
    h, w = field.shape
    y = (np.arange(h, dtype=np.float32)[:, None] + (dv - 0.5) * amp_v * h) % h
    x = (np.arange(w, dtype=np.float32)[None, :] + (du - 0.5) * amp_u * w) % w
    x0 = np.floor(x).astype(np.int32)
    y0 = np.floor(y).astype(np.int32)
    x1 = (x0 + 1) % w
    y1 = (y0 + 1) % h
    tx = x - x0
    ty = y - y0
    top = field[y0, x0] * (1.0 - tx) + field[y0, x1] * tx
    bot = field[y1, x0] * (1.0 - tx) + field[y1, x1] * tx
    return top * (1.0 - ty) + bot * ty


def normal_from_height(height: np.ndarray, strength: float) -> np.ndarray:
    """Periodic Sobel tangent-space normal map (RGB uint8) from float32 height."""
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


def generate_cliff(out_dir: Path, size: int = 1024) -> None:
    rng = np.random.default_rng(194411)

    fold_u = periodic_fbm(size, 3.0, 3.0, 3, 2.0, 0.5, rng)
    fold_v = periodic_fbm(size, 3.0, 3.0, 3, 2.0, 0.5, rng)

    # Conjugate angular rock buttresses (+12 deg / -72 deg) and steep fracture fissures
    crag_a = periodic_fbm(size, 5.0, 9.0, 5, 2.05, 0.54, rng, ridged=True, angle_deg=12.0)
    crag_b = periodic_fbm(size, 8.0, 4.0, 5, 2.05, 0.52, rng, ridged=True, angle_deg=-72.0)
    fissure_steep = periodic_fbm(size, 11.0, 3.0, 4, 2.1, 0.52, rng, ridged=True, angle_deg=-8.0)
    fissure_diag = periodic_fbm(size, 9.0, 6.0, 4, 2.0, 0.50, rng, ridged=True, angle_deg=34.0)

    crag_a = warp_field(crag_a, fold_u, fold_v, 0.04, 0.03)
    crag_b = warp_field(crag_b, fold_v, fold_u, 0.03, 0.04)

    # Discontinuous dipping geological strata & bedding shelves (V = vertical axis on cliffs)
    v_lin = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]
    u_lin = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]
    dip = 0.025 * np.sin(2.0 * math.pi * u_lin) + 0.055 * (fold_v - 0.5)
    bed_v = (v_lin + dip) % 1.0

    strata_raw = (
        0.46 * np.sin(2.0 * math.pi * bed_v * 3.0 + 0.4)
        + 0.30 * np.sin(2.0 * math.pi * bed_v * 7.0 + 1.7)
        + 0.16 * np.sin(2.0 * math.pi * bed_v * 15.0 + 2.8)
        + 0.08 * np.sin(2.0 * math.pi * bed_v * 31.0 + 0.2)
    )
    strata_norm = np.clip(strata_raw * 0.5 + 0.5, 0.0, 1.0)
    seam_break = periodic_fbm(size, 5.0, 8.0, 3, 2.0, 0.5, rng)
    bench_phase = (bed_v * 5.0 + 0.35 * strata_raw + 0.22 * (crag_a - 0.5)) % 1.0
    bench_shelf = np.clip((bench_phase - 0.06) / 0.94, 0.0, 1.0) ** 0.55
    raw_bed_crack = np.clip(np.minimum(bench_phase, 1.0 - bench_phase) / 0.055, 0.0, 1.0) ** 0.75
    bedding_crack = 1.0 - (1.0 - raw_bed_crack) * np.clip(seam_break * 1.25, 0.15, 0.85)

    # Fine fractured spall and mineral micro-grain
    spall = periodic_fbm(size, 28.0, 32.0, 4, 2.0, 0.55, rng, ridged=True)
    micro = periodic_fbm(size, 72.0, 72.0, 2, 2.0, 0.5, rng, ridged=False)

    # Natural 3D shadow crevices and fracture joints
    crack_v = 1.0 - 0.72 * (np.clip((fissure_steep - 0.60) / 0.40, 0.0, 1.0) ** 1.6)
    crack_d = 1.0 - 0.65 * (np.clip((fissure_diag - 0.64) / 0.36, 0.0, 1.0) ** 1.6)
    all_cracks = np.minimum(crack_v, 0.35 + 0.65 * crack_d) * (0.42 + 0.58 * bedding_crack)

    faceted = 0.58 * np.maximum(crag_a, crag_b * 0.90) + 0.42 * (crag_a * 0.5 + crag_b * 0.5)
    terraced = faceted + 0.12 * np.sin(faceted * 15.0) / 15.0
    height = (
        0.56 * terraced
        + 0.20 * bench_shelf
        + 0.11 * strata_norm
        + 0.10 * spall
        + 0.03 * micro
    )
    height = height * (0.48 + 0.52 * all_cracks)
    lo, hi = np.percentile(height, [0.5, 99.5])
    height = np.clip((height - lo) / max(hi - lo, 1e-6), 0.0, 1.0)

    cavity = np.clip(all_cracks * (0.58 + 0.42 * height), 0.0, 1.0)
    cavity = np.clip((cavity - 0.05) / 0.90, 0.08, 1.0)

    weathered = np.clip((height - 0.52) / 0.48, 0.0, 1.0) ** 1.2
    albedo = (
        0.30
        + 0.24 * strata_norm
        + 0.24 * weathered
        + 0.16 * faceted
        + 0.06 * (spall - 0.5)
    ) * (0.34 + 0.66 * cavity)
    albedo = np.clip(albedo * (0.52 / max(float(albedo.mean()), 1e-5)), 0.08, 0.96)

    rough = np.clip(
        0.83 + 0.13 * (1.0 - cavity) - 0.07 * weathered + 0.05 * (micro - 0.5),
        0.72, 0.98,
    )

    detail_rgba = np.stack([
        np.clip(albedo * 255.0 + 0.5, 0, 255),
        np.clip(height * 255.0 + 0.5, 0, 255),
        np.clip(cavity * 255.0 + 0.5, 0, 255),
        np.clip(rough * 255.0 + 0.5, 0, 255),
    ], axis=-1).astype(np.uint8)
    normal_rgb = normal_from_height(height, strength=14.0)

    Image.fromarray(detail_rgba, "RGBA").save(out_dir / "rock_cliff_detail.png", optimize=True)
    Image.fromarray(normal_rgb, "RGB").save(out_dir / "rock_cliff_normal.png", optimize=True)
    print(f"Wrote rock_cliff_detail.png & rock_cliff_normal.png ({size}x{size}, albedo mean={albedo.mean():.3f})")


def generate_scree(out_dir: Path, size: int = 512) -> None:
    rng = np.random.default_rng(194422)

    chutes = periodic_fbm(size, 7.0, 2.0, 4, 2.0, 0.52, rng)
    rubble_coarse = periodic_fbm(size, 18.0, 14.0, 4, 2.1, 0.55, rng, ridged=True, angle_deg=15.0)
    rubble_mid = periodic_fbm(size, 34.0, 38.0, 4, 2.0, 0.56, rng, ridged=True, angle_deg=-25.0)
    gravel_fine = periodic_fbm(size, 85.0, 85.0, 3, 2.0, 0.55, rng, ridged=True)

    boulder_field = periodic_fbm(size, 22.0, 22.0, 3, 2.1, 0.5, rng, ridged=True)
    boulders = np.clip((boulder_field - 0.52) / 0.48, 0.0, 1.0) ** 1.3 * (0.45 + 0.55 * chutes)

    height = (
        0.26 * chutes
        + 0.24 * rubble_coarse
        + 0.22 * rubble_mid
        + 0.16 * gravel_fine
        + 0.24 * boulders
    )
    lo, hi = np.percentile(height, [0.5, 99.5])
    height = np.clip((height - lo) / max(hi - lo, 1e-6), 0.0, 1.0)

    cavity = np.clip(0.32 + 0.68 * (0.55 * height + 0.45 * rubble_mid), 0.10, 1.0)

    albedo = (
        0.34
        + 0.28 * chutes
        + 0.20 * boulders
        + 0.14 * (gravel_fine - 0.5)
        + 0.10 * (rubble_coarse - 0.5)
    ) * (0.42 + 0.58 * cavity)
    albedo = np.clip(albedo * (0.52 / max(float(albedo.mean()), 1e-5)), 0.08, 0.95)
    rough = np.clip(0.88 + 0.09 * (1.0 - cavity) + 0.04 * (gravel_fine - 0.5), 0.82, 0.99)

    detail_rgba = np.stack([
        np.clip(albedo * 255.0 + 0.5, 0, 255),
        np.clip(height * 255.0 + 0.5, 0, 255),
        np.clip(cavity * 255.0 + 0.5, 0, 255),
        np.clip(rough * 255.0 + 0.5, 0, 255),
    ], axis=-1).astype(np.uint8)
    normal_rgb = normal_from_height(height, strength=11.0)

    Image.fromarray(detail_rgba, "RGBA").save(out_dir / "rock_scree_detail.png", optimize=True)
    Image.fromarray(normal_rgb, "RGB").save(out_dir / "rock_scree_normal.png", optimize=True)
    print(f"Wrote rock_scree_detail.png & rock_scree_normal.png ({size}x{size}, albedo mean={albedo.mean():.3f})")


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    generate_cliff(OUT_DIR, size=1024)
    generate_scree(OUT_DIR, size=512)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
