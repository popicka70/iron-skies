#!/usr/bin/env python3
"""Write the mandatory mask-on-source proof for a blueprint trace.

`blueprint_extract.py` saves only the final metric mask. To check that the red
edge really lies on the drawing's own outline, this tool repeats the extraction
up to the flood fill and draws the mask edge in red over the transformed source
view (before the metric resample). It does not write the profile JSON.

Usage:
    python3 tools/blueprint_mask_on_source.py --aircraft c47
    python3 tools/blueprint_mask_on_source.py --aircraft c47 --view side

Outputs `<build/blueprint/<id>/<id>-mask-on-source-<view>.png` for every view
in the blueprint config (side, top, front), at the post-upsample view scale.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import blueprint_extract as extract  # noqa: E402


def flood_view(gray: Image.Image, spec: dict, threshold: int) -> tuple[Image.Image, np.ndarray]:
    """Return the padded source view and its solid silhouette mask."""
    pad = 12
    x0, y0, x1, y1 = spec["crop"]
    view = Image.new("L", (x1 - x0 + 2 * pad, y1 - y0 + 2 * pad), 255)
    left, top = max(0, x0), max(0, y0)
    right, bottom = min(gray.width, x1), min(gray.height, y1)
    region = gray.crop((left, top, right, bottom))
    if float(spec.get("open_px", 0.0)) > 0.0:
        size = max(3, int(round(float(spec["open_px"]))) | 1)
        region = region.filter(ImageFilter.MaxFilter(size)).filter(
            ImageFilter.MinFilter(size))
    if float(spec.get("close_px", 0.0)) > 0.0:
        region = extract.close_ink(region, float(spec["close_px"]), threshold)
    view.paste(region, (pad + left - x0, pad + top - y0))
    view = extract.rotate_view(view, float(spec.get("rotate_deg", 0.0)))

    probe = view.point(lambda v: 0 if v < threshold else 255).convert("RGB")
    ImageDraw.floodfill(probe, (1, 1), (255, 0, 0), thresh=10)
    rgb = np.asarray(probe)
    background = (rgb[..., 0] == 255) & (rgb[..., 1] == 0) & (rgb[..., 2] == 0)
    return view, ~background


def transform(image: Image.Image, mask: np.ndarray, spec: dict) -> tuple[Image.Image, np.ndarray]:
    if spec.get("rotate"):
        # Same direction as `blueprint_extract.extract_views`: PIL's positive
        # angle is counter-clockwise, and np.rot90(k=+1) is counter-clockwise
        # too, so the proof is the extract's view, not its mirror. (A 90-degree
        # proof used to rotate the other way round, which mirrored a plan view
        # about its long axis; on a symmetric plan nobody noticed, but a
        # port/starboard error would have been invisible.)
        turns = int(spec["rotate"]) // 90
        image = image.rotate(90 * turns, expand=True)
        mask = np.rot90(mask, k=turns)
    if spec.get("flip_x"):
        image = image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        mask = mask[:, ::-1]
    if spec.get("flip_y"):
        image = image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        mask = mask[::-1, :]
    # Match `blueprint_extract.extract_views` exactly: the proof must show the
    # mask that is actually saved, not only up to the flood fill (lesson 26).
    # Open the filled mask, drop annotation islands and fill enclosed holes.
    # The metric re-trim and `post_crop_m` only change the saved mask's frame,
    # not the drawn edge, so they are deliberately not applied here (cropping
    # the mask without the image would move the red edge off the drawing).
    mask = extract.open_mask(mask, float(spec.get("open_mask_px", 0.0)))
    mask = extract.drop_small_mask_blobs(mask, int(spec.get("mask_blob_min_px", 0)))
    if spec.get("fill_holes"):
        mask = extract.fill_holes(mask)
    if spec.get("mask_erase_m"):
        # proof must show the saved mask, including the documented open bay
        ref = spec.get("length_m") or spec.get("span_m")
        ppm = mask.shape[1] / float(ref) if ref else 100.0
        mask = extract.erase_mask_regions(mask, ppm, spec["mask_erase_m"])
    return image, mask


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--aircraft", required=True)
    parser.add_argument("--view", action="append", default=[])
    args = parser.parse_args()

    config = json.loads(
        (ROOT / "art" / "aircraft" / args.aircraft / "blueprint.json")
        .read_text(encoding="utf-8"))
    threshold = int(config.get("threshold", 150))
    out_dir = ROOT / "build" / "blueprint" / args.aircraft
    out_dir.mkdir(parents=True, exist_ok=True)

    for name, spec in config["views"].items():
        if args.view and name not in args.view:
            continue
        # A view may name its own drawing (two-source blueprints): rasterise
        # that source, not the config's default, or the crop lands in the
        # wrong page.
        source_config = dict(config)
        if "source" in spec:
            source_config["source"] = spec["source"]
        gray = extract.rasterise(source_config, out_dir)
        view, mask = flood_view(gray, spec, threshold)
        view, mask = transform(view, mask, spec)
        edge = mask & ~(np.asarray(
            Image.fromarray((mask * 255).astype(np.uint8))
            .filter(ImageFilter.MinFilter(5))) > 128)
        rgb = np.asarray(view.convert("RGB")).copy()
        rgb[edge] = (255, 0, 0)
        out = out_dir / f"{args.aircraft}-mask-on-source-{name}.png"
        Image.fromarray(rgb).save(out)
        print(f"{name}: {out}")


if __name__ == "__main__":
    main()
