#!/usr/bin/env python3
"""Clean a raster 3-view before `blueprint_extract.py` digitises it.

Public-domain drawings carry things that are not the aircraft silhouette:
propeller blades, extended wheels, ground lines and aerial wires (a wire from
the canopy to the fin closes a triangle that the flood fill would treat as
solid). Some views also overlap in x/y, so a rectangular crop of one would
catch part of another. This tool applies an ordered list of pixel operations
and writes the cleaned image to the config's `source` path (under the
git-ignored build/ directory; never into reference-photos/).

The same tool replaces the old `blueprint_clean.py` (Bf 109) and
`blueprint_prepare.py` (P-51D) pair: one config block, one implementation.

Config, in `art/aircraft/<id>/blueprint.json`:

    "clean": {
      "input": "reference-photos/<id>/blueprints/<original>",
      "output": "build/blueprint-src/<id>/<clean>.png",  # default: config["source"]
      "canvas": [width, height],                  # optional, white background
      "ops": [
        {"polygon": [[x, y], ...], "value": 255}, # 255 erase, 0 ink solid
        {"rect": [x0, y0, x1, y1], "value": 255},
        {"line": [x0, y0, x1, y1], "width": 6, "value": 255},
        {"move": [x0, y0, x1, y1, x, y]},
        {"seed_fill": [x, y]}
      ]
    },
    "clean_sources": [                            # optional, one per extra view source
      {"input": "docs/art/reference/<id>/<card>.jpg",
       "output": "build/blueprint-src/<id>/<card>-cleaned.png",
       "ops": [{"rect": [x0, y0, x1, y1], "why": "erase a neighbouring view"}]}
    ]

Operations run in list order. `value` defaults to 255 (erase); `0` inks a
rect/line/polygon solid (e.g. inside a spinner whose outline an erased blade
root left open, or across a small drafting gap in the aircraft outline).
`move` copies a box to a new top-left corner, whitens the original and
grows the canvas as needed, so views whose bounding boxes overlap in the
drawing can be given separate, rectangular crops. `seed_fill` floods a hollow
outline with ink.

Usage:
    python3 tools/blueprint_clean.py --aircraft bf109-g6
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]


def ensure_canvas(image: Image.Image, width: int, height: int) -> Image.Image:
    if width <= image.width and height <= image.height:
        return image
    grown = Image.new("L", (max(width, image.width), max(height, image.height)), 255)
    grown.paste(image, (0, 0))
    return grown


def apply_clean(clean: dict) -> None:
    """Apply one clean block and write its output."""
    image = Image.open(ROOT / clean["input"]).convert("L")
    if "canvas" in clean:
        image = ensure_canvas(image, int(clean["canvas"][0]), int(clean["canvas"][1]))
    draw = ImageDraw.Draw(image)

    for op in clean.get("ops", []):
        if "rect" in op:
            draw.rectangle(op["rect"], fill=int(op.get("value", 255)))
        elif "line" in op:
            points = op["line"]  # flat [x0, y0, x1, y1] or a list of points
            draw.line([tuple(p) for p in points] if isinstance(points[0], list) else points, fill=int(op.get("value", 255)),
                      width=int(op.get("width", 5)))
        elif "polygon" in op:
            draw.polygon([tuple(p) for p in op["polygon"]],
                         fill=int(op.get("value", 255)))
        elif "seed_fill" in op:
            ImageDraw.floodfill(image, tuple(op["seed_fill"]), 0, thresh=60)
        elif "move" in op:
            x0, y0, x1, y1, x, y = op["move"]
            region = image.crop((x0, y0, x1, y1))
            draw.rectangle((x0, y0, x1, y1), fill=255)
            image = ensure_canvas(image, x + region.width, y + region.height)
            image.paste(region, (x, y))
            draw = ImageDraw.Draw(image)
        else:
            raise SystemExit(f"unknown clean op: {sorted(op)}")

    target = ROOT / clean["output"]
    target.parent.mkdir(parents=True, exist_ok=True)
    image.save(target)
    print(f"cleaned {clean['input']} -> {clean['output']}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--aircraft", required=True)
    args = parser.parse_args()

    config = json.loads((ROOT / "art" / "aircraft" / args.aircraft / "blueprint.json")
                        .read_text(encoding="utf-8"))
    clean = config.get("clean")
    if not clean:
        raise SystemExit(f"{args.aircraft}: blueprint.json has no clean block")
    primary = dict(clean)
    primary.setdefault("output", config["source"])
    apply_clean(primary)
    # Optional clean blocks for extra sources: a view may name its own drawing
    # (e.g. a solid recognition card for the plan while the side comes from a
    # general arrangement). Each block has its own input/output/ops so one
    # source's erases never leak into another source's views.
    for extra in config.get("clean_sources", []):
        apply_clean(dict(extra))


if __name__ == "__main__":
    main()
