#!/usr/bin/env python3
"""Erase non-airframe ink (propeller blades, lowered gear, aerial wires) from a 3-view.

`tools/blueprint_extract.py` flood-fills each view from its border, so anything
drawn outside the in-flight silhouette becomes part of the mask, and a wire that
closes a region fills it solid. Some drawings show the propeller, the gear down
and the aerial wire; this writes a cleaned copy with those painted white.

Config, in `art/aircraft/<id>/blueprint.json`:

    "clean": {
      "raw": "reference-photos/<id>/blueprints/<original>.jpg",
      "erase": [[[x, y], [x, y], ...], ...],    # polygons in raw pixel coords
      "fill": [[[x, y], ...], ...],             # optional: polygons inked solid
      "move": [[[x0, y0, x1, y1], [x, y]], ...] # optional: relocate a view
    }

`move` copies a box to a new top-left corner (the canvas grows as needed) and
whitens the original, for drawings whose views overlap in x/y so a rectangular
crop of one would also catch another. `fill` inks a polygon solid, e.g. inside a
spinner whose outline an erased blade root left open. Order: erase, fill, move.

The cleaned image is written to the config's `source` path (git-ignored, like the
original). Erase polygons must stay outside the airframe outline so the outline
stays closed.

Usage:
    python3 tools/blueprint_clean.py --aircraft bf109-g6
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
    clean = config["clean"]
    image = Image.open(ROOT / clean["raw"]).convert("RGB")
    draw = ImageDraw.Draw(image)
    for polygon in clean["erase"]:
        draw.polygon([tuple(p) for p in polygon], fill=(255, 255, 255))
    for polygon in clean.get("fill", []):
        draw.polygon([tuple(p) for p in polygon], fill=(0, 0, 0))
    for (x0, y0, x1, y1), (nx, ny) in clean.get("move", []):
        block = image.crop((x0, y0, x1, y1))
        draw.rectangle((x0, y0, x1, y1), fill=(255, 255, 255))
        width = max(image.width, nx + block.width)
        height = max(image.height, ny + block.height)
        if (width, height) != image.size:
            grown = Image.new("RGB", (width, height), (255, 255, 255))
            grown.paste(image, (0, 0))
            image = grown
            draw = ImageDraw.Draw(image)
        image.paste(block, (nx, ny))
    target = ROOT / config["source"]
    image.save(target)
    print(f"erased {len(clean['erase'])} regions -> {target.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
