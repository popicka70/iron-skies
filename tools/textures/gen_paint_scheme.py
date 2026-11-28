#!/usr/bin/env python3
"""Rasterise an aircraft paint scheme (vector data) into projection masters.

The scheme lives in `art/aircraft/<id>/scheme.json` as smooth closed shapes in the
model frame (metres; +X starboard, +Y nose, +Z up). Each *view* is a projection:

    plan_upper / plan_lower   over (x, y), seen from above / below
    side_starboard / side_port over (y, z), seen from +X / -X

The Blender builder projects these images back onto the airframe from world
position and normal and bakes the result into the packed UV atlas
(`tools/blender/aircraft_paint.py`). This replaces the old tileable noise camo,
which had no relation to the airframe and could not express a real pattern,
demarcation line, band or flash.

Shape fields: `color` (a key of `colors`), `points` ([[u, v], ...] in the view's
axes), optional `smooth` (Catmull-Rom closed spline, default true), `soft`
(edge feather in metres, default 0.02 — a sprayed edge).

Usage:
    python3 tools/textures/gen_paint_scheme.py --aircraft spitfire-mk9 \
        --out build/paint/spitfire-mk9
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[2]


def catmull_rom(points: list[list[float]], samples: int = 10) -> list[tuple[float, float]]:
    n = len(points)
    out = []
    for i in range(n):
        p0, p1, p2, p3 = (np.asarray(points[(i + k) % n], float) for k in (-1, 0, 1, 2))
        for j in range(samples):
            t = j / samples
            t2, t3 = t * t, t * t * t
            p = 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
                       + (-p0 + 3 * p1 - 3 * p2 + p3) * t3)
            out.append((float(p[0]), float(p[1])))
    return out


def render_view(view: dict, colors: dict, ppm: float) -> Image.Image:
    (u0, u1), (v0, v1) = view["u_range"], view["v_range"]
    width = int(round((u1 - u0) * ppm))
    height = int(round((v1 - v0) * ppm))
    canvas = np.zeros((height, width, 3), np.float32)
    canvas[:] = np.asarray(colors[view["base"]], np.float32)

    def to_px(u: float, v: float) -> tuple[float, float]:
        # Image rows run from v1 (top) to v0 (bottom).
        return (u - u0) * ppm, (v1 - v) * ppm

    for shape in view.get("shapes", []):
        pts = shape["points"]
        if shape.get("smooth", True) and len(pts) >= 3:
            pts = catmull_rom(pts)
        mask = Image.new("L", (width, height), 0)
        ImageDraw.Draw(mask).polygon([to_px(u, v) for u, v in pts], fill=255)
        soft = float(shape.get("soft", 0.02)) * ppm
        if soft > 0.5:
            mask = mask.filter(ImageFilter.GaussianBlur(soft))
        alpha = np.asarray(mask, np.float32)[..., None] / 255.0
        colour = np.asarray(colors[shape["color"]], np.float32)
        canvas = canvas * (1.0 - alpha) + colour * alpha
    return Image.fromarray(np.clip(canvas, 0, 255).astype(np.uint8))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--aircraft", required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    scheme = json.loads((ROOT / "art" / "aircraft" / args.aircraft / "scheme.json")
                        .read_text(encoding="utf-8"))
    out = args.out or ROOT / "build" / "paint" / args.aircraft
    out.mkdir(parents=True, exist_ok=True)
    ppm = float(scheme.get("ppm", 100))
    record = {"ppm": ppm, "views": {}}
    for name, view in scheme["views"].items():
        image = render_view(view, scheme["colors"], ppm)
        path = out / f"{name}.png"
        image.save(path)
        record["views"][name] = {"file": str(path), "u_range": view["u_range"],
                                 "v_range": view["v_range"]}
        print(f"{name}: {image.width}x{image.height} -> {path}")
    (out / "scheme.json").write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    main()
