"""Produce compact, ranked defect crops from a cockpit geometry JSON report."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

from PIL import Image


VIEW = {
    "glazing_fit": "pilot",
    "frames_hug_glass": "pilot",
    "floating_parts": "side",
    "skin_penetration": "side",
    "pilot_clearance_view": "pilot",
    "symmetry": "top",
}


def slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")[:70] or "defect"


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
        for view in ("pilot", "top", "side")
    }
    width, height = 560, 420
    for rank, defect in enumerate(report.get("ranked_defects", []), start=1):
        view = VIEW.get(defect["check"], "side")
        image = renders[view]
        projection = defect.get("projections", {}).get(view)
        centre_x, centre_y = projection or (image.width / 2, image.height / 2)
        # Crop in render pixels, preserving a worker-sized local context.
        left = max(0, min(image.width - width, round(centre_x - width / 2)))
        top = max(0, min(image.height - height, round(centre_y - height / 2)))
        crop = image.crop((left, top, left + width, top + height))
        output = crop_dir / f"{rank:02d}-{slug(defect['part'])}.jpg"
        crop.save(output, quality=82, optimize=True)
        defect["crop"] = str(output)
        defect["crop_view"] = view
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
