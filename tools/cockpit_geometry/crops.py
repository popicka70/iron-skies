"""Produce compact, ranked defect crops from a cockpit geometry JSON report."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

from PIL import Image


OUTPUT_SIZE = (560, 420)


def slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")[:70] or "defect"


def crop_box(
    image_size: tuple[int, int],
    bounds: tuple[float, float, float, float],
    output_size: tuple[int, int] = OUTPUT_SIZE,
) -> tuple[int, int, int, int]:
    image_width, image_height = image_size
    left, top, right, bottom = bounds
    centre_x, centre_y = (left + right) * 0.5, (top + bottom) * 0.5
    part_width, part_height = max(1.0, right - left), max(1.0, bottom - top)
    aspect = output_size[0] / output_size[1]
    width = max(180.0, part_width * 1.9)
    height = max(160.0, part_height * 1.9)
    if width / height < aspect:
        width = height * aspect
    else:
        height = width / aspect
    width, height = min(float(image_width), width), min(float(image_height), height)
    if width / height < aspect:
        height = min(float(image_height), width / aspect)
    else:
        width = min(float(image_width), height * aspect)
    left = max(0.0, min(float(image_width) - width, centre_x - width * 0.5))
    top = max(0.0, min(float(image_height) - height, centre_y - height * 0.5))
    return round(left), round(top), round(left + width), round(top + height)


def dim_non_highlighted(image: Image.Image) -> Image.Image:
    pixels = image.load()
    for y in range(image.height):
        for x in range(image.width):
            red, green, blue = pixels[x, y][:3]
            highlighted = red > 95 and red > green * 1.45 and red > blue * 1.45
            if not highlighted:
                pixels[x, y] = (round(red * 0.34), round(green * 0.34), round(blue * 0.34))
    return image


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    options = parser.parse_args()
    path = options.report.resolve()
    report = json.loads(path.read_text(encoding="utf-8"))
    render_dir = path.parent / f"{report['aircraft']}_diagnostics"
    crop_dir = path.parent / f"{report['aircraft']}_defects"
    crop_dir.mkdir(parents=True, exist_ok=True)
    for stale in crop_dir.glob("*.jpg"):
        stale.unlink()
    renders = {
        view: Image.open(render_dir / f"{view}.png").convert("RGB")
        for view in ("pilot", "pilot_aft", "top", "side")
    }
    for rank, defect in enumerate(report.get("ranked_defects", []), start=1):
        view = defect.get("crop_view", "pilot")
        image = renders[view]
        projection = defect.get("projections", {}).get(view)
        centre_x, centre_y = projection or (image.width / 2, image.height / 2)
        bounds = defect.get("bounds", {}).get(view)
        if bounds is None:
            bounds = (centre_x - 90, centre_y - 70, centre_x + 90, centre_y + 70)
        crop = image.crop(crop_box(image.size, tuple(bounds))).resize(
            OUTPUT_SIZE, Image.Resampling.LANCZOS)
        crop = dim_non_highlighted(crop)
        output = crop_dir / f"{rank:02d}-{slug(defect['part'])}.jpg"
        crop.save(output, quality=82, optimize=True)
        defect["crop"] = str(output)
        defect["crop_view"] = view
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
