#!/usr/bin/env python3
"""Fit the outline of a shipped LOD0 onto any drawing or photo mask and show the difference.

``blueprint_score.py`` compares a model with the drawing it was lofted from, so a wrong drawing or a
wrong crop still scores well. This compares with a second, independent drawing: the plan may be drawn
at any angle, only rotation, one scale and position are fitted, and the result is an overlay in the
aircraft frame (red = drawing only, blue = model only) with the overlap.

    python3 tools/overlay_drawing.py --aircraft tu2 --image drawing.gif --view top \\
        --box 0 340 1200 1290 --out /tmp/overlays

The drawing is only read and measured. Keep it and the overlay out of the repository unless its licence
allows more (AGENTS.md, open input data only).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from check_airframe_skin import load  # noqa: E402
from measure_planform import SKIP, outline  # noqa: E402

AXES = {"top": (0, 2), "side": (2, 1), "front": (0, 1)}
FIT = 360  # pixels on the long side while fitting


def drawing_mask(image: Image.Image, dark: int, close: int) -> np.ndarray:
    """Everything the outer line of the drawing encloses; thin loose lines are opened away."""
    ink = image.convert("L").point(lambda v: 255 if v < dark else 0)
    ink = ink.filter(ImageFilter.MaxFilter(close)) if close > 1 else ink
    framed = Image.new("L", (ink.width + 4, ink.height + 4), 0)
    framed.paste(ink, (2, 2))
    ImageDraw.floodfill(framed, (0, 0), 128)
    solid = framed.crop((2, 2, ink.width + 2, ink.height + 2)).point(lambda v: 0 if v == 128 else 255)
    solid = solid.filter(ImageFilter.MinFilter(close)) if close > 1 else solid
    return np.asarray(solid.filter(ImageFilter.MinFilter(7)).filter(ImageFilter.MaxFilter(7))) > 0


def largest(mask: np.ndarray) -> np.ndarray:
    """Keep the largest blob of the drawing."""
    from rasterio.features import sieve

    raster = mask.astype(np.uint8)
    low, high = 1, int(raster.sum())
    if not high:
        raise SystemExit("no closed shape in the drawing: try --dark or --close")
    while low < high:  # largest sieve size that still leaves something
        middle = (low + high + 1) // 2
        if sieve(raster, middle, connectivity=4).any():
            low = middle
        else:
            high = middle - 1
    return sieve(raster, low, connectivity=4) > 0


def warp(mask: Image.Image, size: tuple[int, int], p: np.ndarray) -> np.ndarray:
    """Model mask drawn into the drawing frame: ``p`` = angle, log scale, centre x, centre y, flip."""
    angle, log_scale, cx, cy, flip = p
    c, s = np.cos(angle) / np.exp(log_scale), np.sin(angle) / np.exp(log_scale)
    mx, my = mask.width / 2, mask.height / 2
    a, b = c * flip, s * flip
    return np.asarray(mask.transform(size, Image.AFFINE,
                                     (a, b, mx - a * cx - b * cy, -s, c, my + s * cx - c * cy)))


def overlap(a: np.ndarray, b: np.ndarray) -> float:
    return float((a & b).sum() / max((a | b).sum(), 1))


def fit(model: Image.Image, target: np.ndarray, angles: list[float], flips: tuple[int, ...],
        fixed: float | None = None) -> tuple[np.ndarray, float]:
    size = (target.shape[1], target.shape[0])
    ys, xs = np.nonzero(target)
    area = np.asarray(model).sum()
    base = 0.5 * np.log(len(xs) / area) if fixed is None else np.log(fixed)
    starts = sorted((-overlap(warp(model, size, q), target), tuple(q)) for q in
                    (np.array([np.radians(a), base, xs.mean(), ys.mean(), f]) for a in angles for f in flips))
    best, score = None, -1.0
    for value, q in starts[:4]:
        q, value = np.array(q), -value
        step = np.array([np.radians(4), 0.05, 8.0, 8.0, 0.0])
        while step[2] > 0.1:
            moved = False
            for i in ((0, 2, 3) if fixed else (0, 1, 2, 3)):
                for sign in (1, -1):
                    trial = q.copy()
                    trial[i] += sign * step[i]
                    v = overlap(warp(model, size, trial), target)
                    if v > value:
                        q, value, moved = trial, v, True
                        break
            if not moved:
                step /= 2
        if value > score:
            best, score = q, value
    return best, score


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--aircraft", required=True)
    parser.add_argument("--glb", type=Path)
    parser.add_argument("--image", type=Path, required=True)
    parser.add_argument("--box", type=int, nargs=4, help="crop of the view in the drawing, pixels")
    parser.add_argument("--view", choices=tuple(AXES), default="top")
    parser.add_argument("--px-per-m", type=float,
                        help="scale of the drawing, printed by the top view; use it for the other views of the "
                             "same sheet, because lowered gear pulls a free fit off")
    parser.add_argument("--nose", choices=("left", "right"), help="side view: where the nose points")
    parser.add_argument("--dark", type=int, default=150, help="grey below this is ink")
    parser.add_argument("--close", type=int, default=3, help="odd pixel size that closes gaps in the outline")
    parser.add_argument("--out", type=Path, default=Path("build/overlay"))
    args = parser.parse_args()

    glb = args.glb or ROOT / f"game/assets/aircraft/{args.aircraft}/model/{args.aircraft}_lod0.glb"
    tri, _, _ = load(glb, skip=SKIP)
    Image.MAX_IMAGE_PIXELS = None
    art = Image.open(args.image).convert("L")
    art = art.crop(args.box) if args.box else art
    target = largest(drawing_mask(art, args.dark, args.close))
    ys, xs = np.nonzero(target)

    a, b = AXES[args.view]
    lengths = np.ptp(tri.reshape(-1, 3), axis=0)
    metres = max(lengths[a], lengths[b])
    k = FIT / max(target.shape)
    scale = FIT / metres
    model, _ = outline(tri, a, b, scale)
    model = Image.fromarray(model if args.view == "top" else model[::-1])
    small = np.asarray(Image.fromarray(target).resize((int(target.shape[1] * k), int(target.shape[0] * k)), Image.BILINEAR))
    angles = [float(v) for v in range(-180, 180, 15)] if args.view == "top" else [-3.0, 0.0, 3.0]
    flips = {"left": (1,), "right": (-1,), None: (1, -1)}[args.nose] if args.view != "top" else (1,)
    p, score = fit(model, small, angles, flips, args.px_per_m * k / scale if args.px_per_m else None)
    px_per_m = float(np.exp(p[1])) * scale / k

    # Overlay in the aircraft frame at 1300 px: take the drawing back through the fit.
    big_scale = 1300 / metres
    big, _ = outline(tri, a, b, big_scale)
    big = big if args.view == "top" else big[::-1]
    pad = 40
    h, w = big.shape
    model_full = np.zeros((h + 2 * pad, w + 2 * pad), bool)
    model_full[pad:pad + h, pad:pad + w] = big
    angle, log_scale, cx, cy, flip = p
    g = np.exp(log_scale) * scale / big_scale / k
    c, s = np.cos(angle) * g, np.sin(angle) * g
    ox, oy = pad + w / 2, pad + h / 2
    # forward map of the fit: drawing = centre + scale * R(angle) * (flip * u, v)
    coeff = (c * flip, -s, cx / k - c * flip * ox + s * oy, s * flip, c, cy / k - s * flip * ox - c * oy)
    size = (model_full.shape[1], model_full.shape[0])
    lines = np.asarray(art.transform(size, Image.AFFINE, coeff, Image.BILINEAR, fillcolor=255)).astype(float) / 255
    drawn = np.asarray(Image.fromarray(target).transform(size, Image.AFFINE, coeff))
    rgb = np.ones((*model_full.shape, 3))
    rgb[model_full & drawn] = (0.86, 0.86, 0.86)
    rgb[model_full & ~drawn] = (0.45, 0.6, 1.0)
    rgb[~model_full & drawn] = (1.0, 0.5, 0.45)
    rgb *= (0.25 + 0.75 * lines)[..., None]
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / f"{args.aircraft}-{args.view}-{args.image.stem}.png"
    Image.fromarray((rgb * 255).astype(np.uint8)).save(path)
    print(f"{args.aircraft} {args.view} overlap {score:.3f} against {args.image.name} at {px_per_m:.2f} px/m, "
          f"red (drawing only) {((~model_full & drawn).sum() / big_scale ** 2):.2f} m2, "
          f"blue (model only) {((model_full & ~drawn).sum() / big_scale ** 2):.2f} m2 -> {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
