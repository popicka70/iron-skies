#!/usr/bin/env python3
"""Score anti-aliasing variants against the supersampled reference (spec 0037).

Reads the frame sequences written by ``tools/aa_experiment.sh dump`` (one directory
per ``<scene>.<variant>.<WxH>`` under ``<out-dir>/frames``). Every variant flew the
same fixed-timestep path, so frame ``n`` shows the same camera pose in each. Metrics
use 8-bit display luma (0-255):

``mae``      mean absolute error against the reference (aliasing + blur + ghosting).
``psnr``     the same as a peak signal-to-noise ratio, in dB.
``shimmer``  mean absolute frame-to-frame change of the *error* image. Scene motion
             is in both the variant and the reference, so it cancels; what is left is
             edge crawl and flicker introduced by the anti-aliasing itself.
``sharp``    Laplacian energy relative to the reference: above 1 means extra
             high-frequency energy (aliasing or sharpening), below 1 means blur.

    python3 tools/aa_experiment_metrics.py <out-dir> [--reference ssaa] [--json out.json]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

LUMA = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)


def load_luma(path: Path) -> np.ndarray:
    with Image.open(path) as im:
        rgb = np.asarray(im.convert("RGB"), dtype=np.float32)
    return rgb @ LUMA


def laplacian_energy(img: np.ndarray) -> float:
    lap = (4.0 * img[1:-1, 1:-1] - img[:-2, 1:-1] - img[2:, 1:-1]
           - img[1:-1, :-2] - img[1:-1, 2:])
    return float(np.mean(np.abs(lap)))


def score(variant_dir: Path, reference_dir: Path) -> dict | None:
    names = sorted(p.name for p in reference_dir.glob("f*.png"))
    names = [n for n in names if (variant_dir / n).exists()]
    if len(names) < 3:
        return None
    abs_err = 0.0
    sq_err = 0.0
    shimmer = 0.0
    sharp_v = 0.0
    sharp_r = 0.0
    prev_err = None
    for name in names:
        ref = load_luma(reference_dir / name)
        var = load_luma(variant_dir / name)
        if ref.shape != var.shape:
            return None
        err = var - ref
        abs_err += float(np.mean(np.abs(err)))
        sq_err += float(np.mean(err * err))
        sharp_v += laplacian_energy(var)
        sharp_r += laplacian_energy(ref)
        if prev_err is not None:
            shimmer += float(np.mean(np.abs(err - prev_err)))
        prev_err = err
    n = len(names)
    mse = sq_err / n
    return {
        "frames": n,
        "mae": abs_err / n,
        "psnr": float(10.0 * np.log10(255.0 * 255.0 / mse)) if mse > 0 else float("inf"),
        "shimmer": shimmer / (n - 1),
        "sharp": sharp_v / sharp_r if sharp_r > 0 else float("nan"),
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("--reference", default="ssaa")
    parser.add_argument("--json", type=Path)
    args = parser.parse_args(argv)

    frames_root = args.out_dir / "frames"
    groups: dict[tuple[str, str], dict[str, Path]] = {}
    for d in sorted(p for p in frames_root.iterdir() if p.is_dir()):
        parts = d.name.split(".")
        if len(parts) != 3:
            continue
        scene, variant, res = parts
        groups.setdefault((scene, res), {})[variant] = d

    results: dict[str, dict] = {}
    status = 0
    for (scene, res), variants in sorted(groups.items()):
        ref = variants.get(args.reference)
        if ref is None:
            print(f"{scene} {res}: no '{args.reference}' reference — skipped", file=sys.stderr)
            status = 1
            continue
        print(f"\n{scene} {res} (reference: {args.reference})")
        print(f"  {'variant':<16}{'mae':>8}{'psnr dB':>10}{'shimmer':>10}{'sharp':>8}{'frames':>8}")
        rows = []
        for variant, d in variants.items():
            if variant == args.reference:
                continue
            s = score(d, ref)
            if s is None:
                print(f"  {variant:<16} unusable (missing frames or size mismatch)")
                status = 1
                continue
            rows.append((variant, s))
        for variant, s in sorted(rows, key=lambda r: r[1]["shimmer"]):
            print(f"  {variant:<16}{s['mae']:>8.3f}{s['psnr']:>10.2f}{s['shimmer']:>10.3f}"
                  f"{s['sharp']:>8.3f}{s['frames']:>8d}")
            results[f"{scene}.{variant}.{res}"] = s
    if args.json:
        args.json.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
