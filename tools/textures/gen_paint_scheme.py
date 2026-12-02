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
(edge feather in metres, default 0.02 — a sprayed edge) and `opacity` (default 1).

`"type": "mottle"` sprays the colour inside the `points` region as many small,
soft, semi-transparent specks instead of a solid fill (Luftwaffe fuselage mottle):
`density` specks per m² at the top of the region falling to `density_bottom` at
its bottom, `size` [min, max] speck diameter in metres, `opacity`, `soft` and
`seed` (deterministic).

Usage:
    python3 tools/textures/gen_paint_scheme.py --aircraft spitfire-mk9 \
        --out build/paint/spitfire-mk9
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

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


def spray_mottle(canvas: np.ndarray, shape: dict, colors: dict, ppm: float,
                 to_px) -> np.ndarray:
    """Soft semi-transparent specks inside a region, denser towards its top."""
    height, width = canvas.shape[:2]
    pts = shape["points"]
    if shape.get("smooth", True) and len(pts) >= 3:
        pts = catmull_rom(pts)
    region = Image.new("L", (width, height), 0)
    ImageDraw.Draw(region).polygon([to_px(u, v) for u, v in pts], fill=255)
    region_soft = float(shape.get("region_soft", 0.08)) * ppm
    if region_soft > 0.5:
        region = region.filter(ImageFilter.GaussianBlur(region_soft))
    region_a = np.asarray(region, np.float32) / 255.0

    us = [p[0] for p in shape["points"]]
    vs = [p[1] for p in shape["points"]]
    u0, u1, v0, v1 = min(us), max(us), min(vs), max(vs)
    area = (u1 - u0) * (v1 - v0)
    rng = np.random.default_rng(int(shape.get("seed", 1)))
    top, bottom = float(shape.get("density", 60)), float(shape.get("density_bottom", 10))
    size_lo, size_hi = shape.get("size", [0.05, 0.14])
    count = int(area * max(top, bottom) * 1.0)
    specks = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(specks)
    for _ in range(count):
        u = rng.uniform(u0, u1)
        v = rng.uniform(v0, v1)
        f = (v - v0) / max(v1 - v0, 1e-6)          # 0 at the bottom, 1 at the top
        keep = (bottom + (top - bottom) * f) / max(top, bottom)
        if rng.random() > keep:
            continue
        d = rng.uniform(size_lo, size_hi) * ppm
        x, y = to_px(u, v)
        # Slightly irregular specks: two overlapping ellipses.
        for _k in range(2):
            ox, oy = rng.normal(0, 0.18 * d, 2)
            rx, ry = 0.5 * d * rng.uniform(0.7, 1.1), 0.5 * d * rng.uniform(0.6, 1.0)
            draw.ellipse([x + ox - rx, y + oy - ry, x + ox + rx, y + oy + ry],
                         fill=int(255 * rng.uniform(0.55, 1.0)))
    soft = float(shape.get("soft", 0.025)) * ppm
    if soft > 0.5:
        specks = specks.filter(ImageFilter.GaussianBlur(soft))
    alpha = (np.asarray(specks, np.float32) / 255.0 * region_a
             * float(shape.get("opacity", 0.6)))[..., None]
    colour = np.asarray(colors[shape["color"]], np.float32)
    return canvas * (1.0 - alpha) + colour * alpha


DEFAULT_CODE_FONT = "game/assets/fonts/BlackOpsOne-Regular.ttf"


def _code_font(font_path: Path, height_m: float, ppm: float) -> ImageFont.FreeTypeFont:
    """Font size whose cap height is height_m at the view's pixels-per-metre."""
    probe = ImageFont.truetype(str(font_path), 100)
    bbox = probe.getbbox("H")
    cap_ratio = max(0.55, (bbox[3] - bbox[1]) / 100.0)
    return ImageFont.truetype(str(font_path), max(6, int(round(height_m * ppm / cap_ratio))))


def _code_image(text: str, font: ImageFont.FreeTypeFont, fill, outline, outline_px: int,
                tracking_px: float) -> Image.Image:
    """Rasterise tracked text with an optional outline into a transparent image."""
    draw = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    widths = [draw.textlength(ch, font=font) for ch in text]
    cap = font.getbbox("H")[3] - font.getbbox("H")[1]
    pad = outline_px + 4
    width = int(round(sum(widths) + tracking_px * max(0, len(text) - 1))) + 2 * pad
    height = int(round(cap * 1.35)) + 2 * pad
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    pen = ImageDraw.Draw(image)
    x = float(pad)
    baseline = pad + cap
    for char, advance in zip(text, widths):
        pen.text((x, baseline), char, font=font, fill=(*fill, 255), anchor="ls",
                 stroke_width=outline_px,
                 stroke_fill=(*outline, 255) if outline is not None else None)
        x += advance + tracking_px
    return image


def draw_codes(image: Image.Image, view_name: str, view: dict, codes: list[dict],
               colors: dict, ppm: float) -> None:
    """Paint squadron codes and serials into a projection master.

    `codes` entries carry `view`, `text`, `at` [u, v] in view metres, `height_m`
    (cap height), `color`, optional `outline`/`outline_m`, `tracking_m` and
    `mirror` (port-side views need the text mirrored so it reads correctly
    from outside).
    """
    u0, u1 = view["u_range"]
    v0, v1 = view["v_range"]
    for code in codes:
        if code.get("view") != view_name:
            continue
        font_path = ROOT / code.get("font", DEFAULT_CODE_FONT)
        if not font_path.exists():
            raise SystemExit(f"missing code font {font_path}")
        font = _code_font(font_path, float(code["height_m"]), ppm)
        outline = code.get("outline")
        outline_px = int(round(float(code.get("outline_m", 0.0)) * ppm))
        tracking_px = float(code.get("tracking_m", 0.0)) * ppm
        text = _code_image(code["text"], font, colors[code["color"]],
                           colors[outline] if outline else None, outline_px, tracking_px)
        if code.get("mirror"):
            text = text.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        u, v = code["at"]
        px = (u - u0) * ppm
        py = (v1 - v) * ppm
        image.paste(text, (int(round(px - text.width / 2)),
                           int(round(py - text.height / 2))), text)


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
        if shape.get("type") == "mottle":
            canvas = spray_mottle(canvas, shape, colors, ppm, to_px)
            continue
        pts = shape["points"]
        if shape.get("smooth", True) and len(pts) >= 3:
            pts = catmull_rom(pts)
        mask = Image.new("L", (width, height), 0)
        ImageDraw.Draw(mask).polygon([to_px(u, v) for u, v in pts], fill=255)
        soft = float(shape.get("soft", 0.02)) * ppm
        if soft > 0.5:
            mask = mask.filter(ImageFilter.GaussianBlur(soft))
        alpha = np.asarray(mask, np.float32)[..., None] / 255.0
        alpha *= float(shape.get("opacity", 1.0))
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
    codes = scheme.get("codes", [])
    for name, view in scheme["views"].items():
        image = render_view(view, scheme["colors"], ppm)
        draw_codes(image, name, view, codes, scheme["colors"], ppm)
        path = out / f"{name}.png"
        image.save(path)
        record["views"][name] = {"file": str(path), "u_range": view["u_range"],
                                 "v_range": view["v_range"]}
        print(f"{name}: {image.width}x{image.height} -> {path}")
    record["codes"] = codes
    if "side_outboard" in scheme:
        record["side_outboard"] = scheme["side_outboard"]
    (out / "scheme.json").write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    main()
