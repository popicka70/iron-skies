"""Generate the deterministic seed textures for the P-47D-25.

The scheme in `art/aircraft/p47d-25/scheme.json` is baked over the albedo by
`tools/blender/build_p47d.py`; these images only seed the first build (the
builder needs an image to load before the bake replaces it). Olive drab 41 /
neutral grey 43 with a restrained patch variation, plus the normal and ORM
maps that the first build uses until the baked atlas normal/AO replace them.

Usage:

    python3 tools/textures/gen_p47d_textures.py [--size 2048]
"""

from __future__ import annotations

import argparse
import os

import numpy as np
from PIL import Image

from texture_common import add_wear


def periodic_noise(size: int, sigma: float, rng: np.random.Generator) -> np.ndarray:
    white = rng.standard_normal((size, size))
    spectrum = np.fft.fft2(white)
    freq = np.fft.fftfreq(size)
    fx, fy = np.meshgrid(freq, freq)
    kernel = np.exp(-2.0 * (np.pi**2) * (sigma**2) * (fx * fx + fy * fy))
    smoothed = np.real(np.fft.ifft2(spectrum * kernel))
    smoothed -= smoothed.min()
    peak = smoothed.max()
    if peak > 1e-9:
        smoothed /= peak
    return smoothed


def smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - edge0) / max(1e-9, edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def build_albedo(size: int, rng: np.random.Generator) -> np.ndarray:
    broad = periodic_noise(size, size / 30.0, rng)
    fine = periodic_noise(size, size / 140.0, rng)
    field = np.clip((0.8 * broad + 0.2 * fine - 0.5) * 2.2 + 0.5, 0.0, 1.0)
    mask = smoothstep(0.47, 0.53, field)

    # Olive drab 41 (upper) and neutral grey 43 (underside), approximately
    # linearised sRGB. The real demarcation is painted by the scheme bake.
    od = np.array([0.150, 0.150, 0.085], dtype=np.float32)
    grey = np.array([0.330, 0.335, 0.330], dtype=np.float32)
    variation = 0.96 + 0.08 * periodic_noise(size, size / 220.0, rng)
    base = od[None, None, :] * (1.0 - mask[..., None]) + grey[None, None, :] * mask[..., None]
    base = base * variation[..., None]
    return add_wear(base, size, rng)


def build_height(size: int, rng: np.random.Generator) -> np.ndarray:
    return 0.75 * periodic_noise(size, size / 90.0, rng) + 0.25 * periodic_noise(size, size / 500.0, rng)


def height_to_normal(height: np.ndarray, strength: float = 1.2) -> np.ndarray:
    dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * 0.5
    dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * 0.5
    nx = -dx * strength
    ny = -dy * strength
    nz = np.ones_like(height)
    length = np.sqrt(nx * nx + ny * ny + nz * nz)
    return np.stack([nx / length, ny / length, nz / length], axis=-1) * 0.5 + 0.5


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--size", type=int, default=2048)
    parser.add_argument("--seed", type=int, default=194406)
    parser.add_argument("--out", default="game/assets/aircraft/p47d-25/model/textures")
    args = parser.parse_args()

    rng = np.random.default_rng(args.seed)
    os.makedirs(args.out, exist_ok=True)

    albedo = build_albedo(args.size, rng)
    height = build_height(args.size, rng)
    normal = height_to_normal(height)
    rough = 0.55 + 0.14 * height
    orm = np.stack([np.ones_like(rough), rough, np.full_like(rough, 0.05)], axis=-1)

    def save(array: np.ndarray, name: str) -> None:
        data = (np.clip(array, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
        path = os.path.join(args.out, name)
        Image.fromarray(data, mode="RGB").save(path)
        print(f"wrote {path}")

    save(albedo, "p47_camo_albedo.png")
    save(normal, "p47_camo_normal.png")
    save(orm, "p47_camo_orm.png")


if __name__ == "__main__":
    main()
