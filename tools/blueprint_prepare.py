#!/usr/bin/env python3
"""Clean a raster 3-view before `blueprint_extract.py` digitises it.

Some public-domain drawings carry things that are not the aircraft silhouette:
propeller blades, extended wheels, ground lines, aerial wires (a wire from the
canopy to the fin closes a triangle that the flood fill would treat as solid).
The optional `prepare` block of `art/aircraft/<id>/blueprint.json` lists white
erase operations in source-pixel coordinates; this tool applies them and writes
the cleaned image to the config's `source` path (under the git-ignored build/).

    "prepare": {
      "input": "reference-photos/<id>/blueprints/<original>.png",
      "erase": [
        {"rect": [x0, y0, x1, y1]},
        {"line": [x0, y0, x1, y1], "width": 6},
        {"move": [x0, y0, x1, y1, x, y]},
        {"seed_fill": [x, y]}
      ],
      "canvas": [width, height]
    }

`canvas` enlarges the image (white) first; `move` pastes a region at (x, y) and
blanks the original, so views whose bounding boxes overlap in the drawing can
be given separate, rectangular crops. `seed_fill` floods a hollow outline (e.g. a
spinner whose outline is cut by an erased blade) with ink first. Operations run
in order.

Usage:
    python3 tools/blueprint_prepare.py --aircraft p51d-25
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--aircraft", required=True)
    args = parser.parse_args()

    config = json.loads((ROOT / "art" / "aircraft" / args.aircraft / "blueprint.json")
                        .read_text(encoding="utf-8"))
    prepare = config.get("prepare")
    if not prepare:
        raise SystemExit("blueprint.json has no prepare block")
    image = Image.open(ROOT / prepare["input"]).convert("L")
    if "canvas" in prepare:
        canvas = Image.new("L", tuple(prepare["canvas"]), 255)
        canvas.paste(image, (0, 0))
        image = canvas
    draw = ImageDraw.Draw(image)
    for op in prepare.get("erase", []):
        if "rect" in op:
            draw.rectangle(op["rect"], fill=255)
        elif "line" in op:
            draw.line(op["line"], fill=255, width=int(op.get("width", 5)))
        elif "move" in op:
            x0, y0, x1, y1, x, y = op["move"]
            region = image.crop((x0, y0, x1, y1))
            draw.rectangle((x0, y0, x1, y1), fill=255)
            image.paste(region, (x, y))
        elif "seed_fill" in op:
            ImageDraw.floodfill(image, tuple(op["seed_fill"]), 0, thresh=60)
        elif "polygon" in op:
            draw.polygon([tuple(p) for p in op["polygon"]], fill=255)
    target = ROOT / config["source"]
    target.parent.mkdir(parents=True, exist_ok=True)
    image.save(target)
    print(f"cleaned {prepare['input']} -> {config['source']}")


if __name__ == "__main__":
    main()
