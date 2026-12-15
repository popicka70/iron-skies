#!/usr/bin/env python3
"""Generate project-original low-AGL ground clutter atlas (ADR-0015 / Spec 0044).

Outputs under game/assets/clutter/:
  - clutter_atlas.png (512x512 RGBA8, 2x2 cells: meadow grass, tall grass, shrub bush, dry scrub)
  - LICENSE           (protected in-house asset notice pointing to LICENSE-ASSETS.md)

Usage:
  python3 tools/textures/gen_clutter_textures.py --self-test
"""

from __future__ import annotations

import argparse
import math
import random
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "game" / "assets" / "clutter"
CELL = 256


def _clamp_rgb(r: float, g: float, b: float) -> tuple[int, int, int]:
    return (
        max(0, min(255, int(round(r)))),
        max(0, min(255, int(round(g)))),
        max(0, min(255, int(round(b)))),
    )


def _draw_grass_blade(
    draw: ImageDraw.ImageDraw,
    bx: float,
    by: float,
    height: float,
    lean: float,
    curve: float,
    base_width: float,
    base_col: tuple[int, int, int],
    tip_col: tuple[int, int, int],
) -> None:
    steps = 7
    left_pts: list[tuple[float, float]] = []
    right_pts: list[tuple[float, float]] = []
    for i in range(steps + 1):
        t = i / steps
        w = base_width * (1.0 - t) ** 0.72
        x = bx + lean * t + curve * (t * t)
        y = by - height * t
        left_pts.append((x - w * 0.5, y))
        right_pts.append((x + w * 0.5, y))

    # Draw in 3 vertical gradient segments so base reads rich shaded olive and tips catch sun.
    for seg_i, (t0, t1) in enumerate(((0.0, 0.35), (0.30, 0.72), (0.65, 1.0))):
        i0 = int(round(t0 * steps))
        i1 = int(round(t1 * steps))
        poly = left_pts[i0 : i1 + 1] + list(reversed(right_pts[i0 : i1 + 1]))
        mix_t = 0.5 * (t0 + t1)
        col = _clamp_rgb(
            base_col[0] + (tip_col[0] - base_col[0]) * mix_t,
            base_col[1] + (tip_col[1] - base_col[1]) * mix_t,
            base_col[2] + (tip_col[2] - base_col[2]) * mix_t,
        ) + (255,)
        if len(poly) >= 3:
            draw.polygon(poly, fill=col)


def _render_grass_cell(tall: bool, seed: int) -> Image.Image:
    rng = random.Random(seed)
    img = Image.new("RGBA", (CELL, CELL), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    base_y = CELL - 2
    count = 36 if not tall else 30

    for _ in range(count):
        bx = rng.uniform(CELL * 0.14, CELL * 0.86)
        norm_x = (bx - CELL * 0.5) / (CELL * 0.5)
        h = CELL * (rng.uniform(0.46, 0.88) if tall else rng.uniform(0.36, 0.74))
        lean = norm_x * rng.uniform(24.0, 62.0) + rng.uniform(-16.0, 16.0)
        curve = rng.uniform(-22.0, 22.0) + norm_x * 16.0
        w = rng.uniform(5.5, 9.5) if not tall else rng.uniform(4.0, 7.2)

        if tall:
            # Autumn/wheat-verge straw and olive grass
            base_col = (
                int(68 + rng.uniform(-8, 8)),
                int(82 + rng.uniform(-10, 10)),
                int(36 + rng.uniform(-6, 6)),
            )
            tip_col = (
                int(164 + rng.uniform(-16, 18)),
                int(152 + rng.uniform(-14, 14)),
                int(74 + rng.uniform(-10, 10)),
            )
        else:
            # European meadow pasture grass
            base_col = (
                int(48 + rng.uniform(-8, 8)),
                int(72 + rng.uniform(-8, 10)),
                int(30 + rng.uniform(-6, 6)),
            )
            tip_col = (
                int(108 + rng.uniform(-12, 14)),
                int(134 + rng.uniform(-12, 14)),
                int(58 + rng.uniform(-8, 10)),
            )

        _draw_grass_blade(draw, bx, base_y, h, lean, curve, w, base_col, tip_col)

        # Optional seed panicle at top of tall grass stalks
        if tall and rng.random() < 0.45:
            tx = bx + lean + curve
            ty = base_y - h
            for k in range(4):
                oy = ty + k * 7.0
                ox = tx + rng.uniform(-4.5, 4.5)
                draw.ellipse((ox - 3.0, oy - 4.5, ox + 3.0, oy + 4.5), fill=tip_col + (255,))
    return img


def _render_shrub_cell(dry_scrub: bool, seed: int) -> Image.Image:
    rng = random.Random(seed)
    img = Image.new("RGBA", (CELL, CELL), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    cx = CELL * 0.5
    base_y = CELL - 2

    twig_col = (68, 52, 38, 255) if not dry_scrub else (94, 78, 56, 255)
    stems = 9 if not dry_scrub else 11
    anchors: list[tuple[float, float]] = []
    for i in range(stems):
        spread = (i / (stems - 1) - 0.5) * 1.45 + rng.uniform(-0.12, 0.12)
        length = CELL * rng.uniform(0.44, 0.80)
        ex = cx + math.sin(spread) * length * 0.92
        ey = base_y - math.cos(spread * 0.72) * length
        sx = cx + spread * 18.0
        draw.line((sx, base_y, ex, ey), fill=twig_col, width=4)
        anchors.append((ex, ey))
        anchors.append((0.5 * (sx + ex), 0.55 * base_y + 0.45 * ey))
        # Fork
        ang2 = spread + rng.choice((-0.42, 0.42))
        fx = 0.4 * sx + 0.6 * ex
        fy = 0.4 * base_y + 0.6 * ey
        tx = fx + math.sin(ang2) * length * 0.36
        ty = fy - math.cos(ang2 * 0.7) * length * 0.36
        draw.line((fx, fy, tx, ty), fill=twig_col, width=3)
        anchors.append((tx, ty))

    leaves_per_anchor = 10 if not dry_scrub else 7
    for ax, ay in anchors:
        h_frac = max(0.0, min(1.0, (base_y - ay) / (CELL * 0.82)))
        for _ in range(leaves_per_anchor):
            ox = ax + rng.uniform(-22.0, 22.0)
            oy = ay + rng.uniform(-20.0, 20.0)
            if oy > CELL - 4:
                oy = CELL - 5
            r = rng.uniform(7.5, 14.5) if not dry_scrub else rng.uniform(5.5, 11.0)
            ang = rng.uniform(0.0, math.tau)
            ca, sa = math.cos(ang), math.sin(ang)
            pts = [
                (ox - r * ca, oy - r * sa),
                (ox - r * 0.55 * sa, oy + r * 0.55 * ca),
                (ox + r * ca, oy + r * sa),
                (ox + r * 0.55 * sa, oy - r * 0.55 * ca),
            ]
            shade = (0.76 + 0.32 * h_frac) * rng.uniform(0.86, 1.12)
            if dry_scrub:
                col = _clamp_rgb(104 * shade, 98 * shade, 56 * shade) + (255,)
            else:
                col = _clamp_rgb(66 * shade, 96 * shade, 42 * shade) + (255,)
            draw.polygon(pts, fill=col)

    return img


def _dilate_rgb(img: Image.Image, iters: int = 8) -> Image.Image:
    arr = np.asarray(img.convert("RGBA"), dtype=np.float32)
    mask = arr[..., 3] > 20.0
    rgb = arr[..., :3].copy()
    for _ in range(iters):
        if np.all(mask):
            break
        acc = np.zeros_like(rgb)
        wsum = np.zeros(mask.shape, dtype=np.float32)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            sm = np.roll(mask, (dy, dx), axis=(0, 1))
            sr = np.roll(rgb, (dy, dx), axis=(0, 1))
            w = sm.astype(np.float32)
            acc += sr * w[..., None]
            wsum += w
        fill = (~mask) & (wsum > 0.5)
        if not np.any(fill):
            break
        rgb[fill] = acc[fill] / wsum[fill, None]
        mask = mask | fill
    out = np.dstack([np.clip(rgb + 0.5, 0, 255).astype(np.uint8), arr[..., 3].astype(np.uint8)])
    return Image.fromarray(out, mode="RGBA")


def build_atlas() -> Image.Image:
    atlas = Image.new("RGBA", (CELL * 2, CELL * 2), (0, 0, 0, 0))
    cells = [
        ((0, 0), _render_grass_cell(tall=False, seed=194410)),
        ((CELL, 0), _render_grass_cell(tall=True, seed=194411)),
        ((0, CELL), _render_shrub_cell(dry_scrub=False, seed=194412)),
        ((CELL, CELL), _render_shrub_cell(dry_scrub=True, seed=194413)),
    ]
    for (ox, oy), cell_img in cells:
        atlas.paste(cell_img, (ox, oy))
    return _dilate_rgb(atlas, iters=10)


def _write_license(out_dir: Path) -> None:
    (out_dir / "LICENSE").write_text(
        "Ground clutter atlas assets (spec 0044)\n"
        "======================================\n\n"
        "The ground clutter texture atlas (clutter_atlas.png) generated by\n"
        "tools/textures/gen_clutter_textures.py is original in-house work.\n"
        "Copyright (c) 2026 Pavel Opicka (GitHub: popicka70). All rights reserved.\n"
        "Licence: LICENSE-ASSETS.md in the repository root (ADR-0015).\n",
        encoding="utf-8",
    )


def _self_test(atlas_path: Path) -> int:
    if not atlas_path.is_file():
        print(f"FAIL: missing {atlas_path}")
        return 1
    img = Image.open(atlas_path)
    if img.size != (CELL * 2, CELL * 2):
        print(f"FAIL: unexpected atlas size {img.size}")
        return 1
    arr = np.asarray(img.convert("RGBA"), dtype=np.float32) / 255.0
    for idx, (cx, cy) in enumerate(((0, 0), (CELL, 0), (0, CELL), (CELL, CELL))):
        sub = arr[cy : cy + CELL, cx : cx + CELL]
        cov = float((sub[..., 3] > 0.40).mean())
        if not (0.12 <= cov <= 0.78):
            print(f"FAIL: cell {idx} coverage {cov:.3f} out of range")
            return 1
        bottom_cov = float((sub[-16:, :, 3] > 0.40).mean())
        if bottom_cov < 0.08:
            print(f"FAIL: cell {idx} bottom anchor too sparse ({bottom_cov:.3f})")
            return 1
    print(f"OK clutter_atlas.png: size={img.size} alpha_mean={float(arr[..., 3].mean()):.3f}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    _write_license(OUT_DIR)
    atlas = build_atlas()
    atlas_path = OUT_DIR / "clutter_atlas.png"
    atlas.save(atlas_path, optimize=True)
    print(f"clutter_atlas.png {atlas.size}")
    return _self_test(atlas_path) if args.self_test else 0


if __name__ == "__main__":
    raise SystemExit(main())
