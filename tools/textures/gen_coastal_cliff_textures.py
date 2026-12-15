#!/usr/bin/env python3
"""Generate seamless procedural coastal chalk cliff detail & normal textures.

Original project-authored procedural asset generator (ADR-0015 / LICENSE-ASSETS.md;
see game/assets/terrain/cliffs/LICENSE).

Outputs (linear data, tileable, deterministic):
  - game/assets/terrain/cliffs/chalk_cliff_detail.png (512x512 RGBA):
      R = chalk albedo modulation (mean ~0.78: bright cream-white chalk + flint seams)
      G = geological cliff height (vertical fracture flutes + horizontal bedding)
      B = crevice & rain-streak AO (0.28..1.0)
      A = roughness (0.84..0.97)
  - game/assets/terrain/cliffs/chalk_cliff_normal.png (512x512 RGB):
      tangent-space normal map derived from the chalk heightfield
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from gen_terrain_rock_textures import (  # noqa: E402
    normal_from_height,
    periodic_fbm,
    warp_field,
)

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "game" / "assets" / "terrain" / "cliffs"


def build_chalk_arrays(size: int = 512) -> tuple[np.ndarray, np.ndarray]:
    """Synthesize deterministic tileable chalk cliff detail (RGBA) & normal (RGB)."""
    rng = np.random.default_rng(194008)

    fold_u = periodic_fbm(size, 3.0, 2.0, 3, 2.0, 0.5, rng)
    fold_v = periodic_fbm(size, 3.0, 2.0, 3, 2.0, 0.5, rng)

    # Steep vertical chalk erosion flutes & buttresses (V = vertical axis)
    flute_a = periodic_fbm(size, 14.0, 3.0, 5, 2.05, 0.54, rng, ridged=True, angle_deg=4.0)
    flute_b = periodic_fbm(size, 22.0, 4.0, 4, 2.05, 0.52, rng, ridged=True, angle_deg=-7.0)
    flute_a = warp_field(flute_a, fold_u, fold_v, 0.03, 0.02)

    # Horizontal Cretaceous chalk bedding planes & thin dark flint-nodule courses
    v_lin = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]
    u_lin = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]
    bed_dip = 0.014 * np.sin(2.0 * math.pi * u_lin) + 0.024 * (fold_v - 0.5)
    bed_v = (v_lin + bed_dip) % 1.0

    flint_band = (
        0.48 * np.sin(2.0 * math.pi * bed_v * 6.0 + 0.6)
        + 0.32 * np.sin(2.0 * math.pi * bed_v * 14.0 + 1.9)
        + 0.20 * np.sin(2.0 * math.pi * bed_v * 28.0 + 0.3)
    )
    nodule_break = periodic_fbm(size, 18.0, 10.0, 3, 2.0, 0.5, rng)
    flint_seam = np.clip((flint_band - 0.62) / 0.38, 0.0, 1.0) * np.clip(nodule_break * 1.4, 0.25, 1.0)

    # Vertical rain-wash streaks & fine fractured chalk grain
    rain_streak = periodic_fbm(size, 16.0, 2.0, 4, 2.0, 0.52, rng)
    chalk_grain = periodic_fbm(size, 48.0, 48.0, 3, 2.0, 0.5, rng)

    height = (
        0.54 * flute_a
        + 0.24 * flute_b
        + 0.14 * (0.5 + 0.5 * flint_band)
        + 0.08 * chalk_grain
    )
    height = np.clip(height * (1.0 - 0.22 * flint_seam), 0.0, 1.0)
    lo, hi = np.percentile(height, [0.5, 99.5])
    height = np.clip((height - lo) / max(hi - lo, 1e-6), 0.0, 1.0)

    cavity = np.clip(0.55 + 0.45 * height - 0.28 * flint_seam - 0.14 * (1.0 - rain_streak), 0.28, 1.0)
    albedo = np.clip(
        (0.76 + 0.16 * height + 0.06 * (chalk_grain - 0.5)) * (0.72 + 0.28 * cavity) * (1.0 - 0.24 * flint_seam),
        0.35, 0.98,
    )
    albedo = np.clip(albedo * (0.78 / max(float(albedo.mean()), 1e-5)), 0.35, 0.98)
    rough = np.clip(0.86 + 0.09 * (1.0 - cavity) + 0.03 * (chalk_grain - 0.5), 0.84, 0.97)

    detail_rgba = np.stack([
        np.clip(albedo * 255.0 + 0.5, 0, 255),
        np.clip(height * 255.0 + 0.5, 0, 255),
        np.clip(cavity * 255.0 + 0.5, 0, 255),
        np.clip(rough * 255.0 + 0.5, 0, 255),
    ], axis=-1).astype(np.uint8)
    normal_rgb = normal_from_height(height, strength=10.5)
    return detail_rgba, normal_rgb


def self_test() -> int:
    detail, normal = build_chalk_arrays(size=512)
    alb = detail[:, :, 0].astype(np.float32) / 255.0
    h_chan = detail[:, :, 1].astype(np.float32)
    h_seam = float(np.abs(h_chan[:, 0] - h_chan[:, -1]).mean())
    v_seam = float(np.abs(h_chan[0, :] - h_chan[-1, :]).mean())
    h_int = float(np.abs(h_chan[:, 1:] - h_chan[:, :-1]).mean())
    v_int = float(np.abs(h_chan[1:, :] - h_chan[:-1, :]).mean())
    h_excess = h_seam - h_int
    v_excess = v_seam - v_int
    n_vec = normal.astype(np.float32) / 255.0 * 2.0 - 1.0
    n_err = float(np.abs(np.linalg.norm(n_vec, axis=-1) - 1.0).max())
    if not (0.70 <= float(alb.mean()) <= 0.86):
        raise SystemExit(f"chalk albedo mean out of range: {alb.mean():.3f}")
    if h_excess > 4.0 or v_excess > 4.0:
        raise SystemExit(f"chalk seam excess too high: h_ex={h_excess:.2f} v_ex={v_excess:.2f}")
    if n_err > 0.05:
        raise SystemExit(f"chalk normal length error too high: {n_err:.4f}")
    print(f"gen_coastal_cliff_textures self-test OK (mean={alb.mean():.3f}, h_seam={h_seam:.2f}/int={h_int:.2f}, v_seam={v_seam:.2f}/int={v_int:.2f}, n_err={n_err:.4f})")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true", help="verify periodicity and normal math without writing files")
    args = parser.parse_args()
    if args.self_test:
        return self_test()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    detail, normal = build_chalk_arrays(size=512)
    Image.fromarray(detail, "RGBA").save(OUT_DIR / "chalk_cliff_detail.png", optimize=True)
    Image.fromarray(normal, "RGB").save(OUT_DIR / "chalk_cliff_normal.png", optimize=True)
    print(f"Wrote chalk_cliff_detail.png & chalk_cliff_normal.png (512x512) in {OUT_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
