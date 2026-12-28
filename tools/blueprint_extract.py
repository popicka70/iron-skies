#!/usr/bin/env python3
"""Turn a public-domain/CC0 3-view drawing into metric silhouette masks and profiles.

The aircraft builders used to carry hand-guessed station tables, which is why the
models drifted from the real shapes. This tool makes the drawing the source of
truth instead: each view of the drawing is cropped, flood-filled into a solid
silhouette, put into a canonical orientation and resampled to a fixed metric scale.
From those masks it writes the outline curves the builders loft from.

Config (`art/aircraft/<id>/blueprint.json`, committed):

    {
      "source": "reference-photos/aircraft/<id>/blueprints/<file>.svg",  # git-ignored
      "license": "CC0", "density": 600,
      "views": {
        "side": {"crop": [x0, y0, x1, y1], "flip_x": true,
                 "length_m": 9.12, "height_from": "length"},
        "top":  {"crop": [...], "flip_x": true, "length_m": 9.12, "span_m": 11.23}
      },
      "stretch": [{"from_m": 0.55, "to_m": 1.95, "add_m": 0.35}],  # optional
      "upsample": 4,          # optional integer Lanczos upscale first
      "close_px": 10,         # optional disk closing (diameter) on the ink
      "blob_min_px": 64,      # optional drop ink components below this area
      # Per view, optional post-upsample keys: "open_mask_px",
      # "mask_blob_min_px" (the mask is re-trimmed after dropping the islands),
      # "post_crop_m" (x0,y0,x1,y1 in canonical metres, e.g. to crop a
      # vertically compressed card to its drawn fin-top-to-belly height),
      # "mask_erase_m" (open-air boxes in canonical metres, applied after the
      # metric resample; a twin-boom bay enclosed by the drawing's own lines)
      # and "stretch" (a per-view override of the config list above; [] = none).
      "front": {"crop": [...], "span_m": 9.92, "exclude_m": 2.0}
    }

Low-resolution plates (the Ju 88 NAN recognition plate) need the preprocessing
that used to be a hand-made derived image: upsampling, then closing the dark ink
so thin white interior detail lines cannot leak the flood fill, then dropping
isolated specks. `close_px` is the diameter of a disk structuring element in
post-upsample pixels; `blob_min_px` is measured on that same raster.

Canonical orientation: nose to the right. Side view rows run top->bottom (+Z up);
top view rows run +X (starboard) -> -X. `stretch` inserts length between two
stations measured aft of the nose tip, e.g. to turn a Mk V drawing into a Mk IX.

Outputs (default `build/blueprint/<id>/`, git-ignored):

    <id>-side.png, <id>-top.png       solid masks at --ppm pixels per metre
    <id>-blueprint.json               ppm, size and per-view extents

and, with --profiles, the committed `art/aircraft/<id>/profiles.json`: per station
(metres aft of the nose tip) the side-view top/bottom Z and the plan-view half
width of the whole silhouette, plus the wing/tail leading/trailing edges per span
station. Builders pick the ranges they need from it.

Only use CC0/public-domain drawings for profiles that end up in shipped geometry;
CC BY-SA drawings are fine for visual cross-checks but not for tracing.

Usage:
    python3 tools/blueprint_extract.py --aircraft spitfire-mk9 --profiles
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from reference_paths import resolve_reference_path  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PPM = 100.0


def score_hide_names(config: dict) -> list[str]:
    """Object-name prefixes hidden from the model silhouette during scoring.

    A declared variant protrusion that the drawing predates (the Bf 110 G-4's
    FuG 220 radar array) is modelled but excluded from the silhouette render, so
    the score measures the airframe the drawing actually shows. Absent key =
    nothing hidden (byte-identical for every existing type).
    """
    return [str(name) for name in config.get("score_hide", [])]


def load_config(aircraft: str) -> dict:
    path = ROOT / "art" / "aircraft" / aircraft / "blueprint.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _disk_offsets(radius: float) -> list[tuple[int, int]]:
    k = int(np.ceil(radius))
    return [(dy, dx) for dy in range(-k, k + 1) for dx in range(-k, k + 1)
            if dx * dx + dy * dy <= radius * radius]


def close_ink(gray: Image.Image, close_px: float, threshold: int) -> Image.Image:
    """Morphological closing of the dark ink with a disk (diameter close_px).

    Closing the ink seals thin white interior detail lines that would otherwise
    connect to the page border and make the flood fill leak through the whole
    view (the Ju 88 recognition plate).
    """
    ink = np.asarray(gray) < threshold
    offsets = _disk_offsets(0.5 * float(close_px))
    dilated = np.zeros_like(ink)
    for dy, dx in offsets:
        dilated |= np.roll(np.roll(ink, dy, axis=0), dx, axis=1)
    eroded = np.ones_like(ink)
    for dy, dx in offsets:
        eroded &= np.roll(np.roll(dilated, dy, axis=0), dx, axis=1)
    return Image.fromarray(np.where(eroded, 0, 255).astype(np.uint8))


def drop_small_blobs(gray: Image.Image, min_px: int, threshold: int) -> Image.Image:
    """Remove isolated ink components smaller than min_px (JPEG/scan specks).

    Runs are labelled row by row and merged with a union-find, which is cheap:
    a 4x plate has thousands of ink runs, not millions.
    """
    ink = np.asarray(gray) < threshold
    height, width = ink.shape
    parent: list[int] = []
    runs: list[tuple[int, int, int, int]] = []

    def find(label: int) -> int:
        while parent[label] != label:
            parent[label] = parent[parent[label]]
            label = parent[label]
        return label

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    previous: list[tuple[int, int, int]] = []
    for y in range(height):
        row = ink[y]
        current: list[tuple[int, int, int]] = []
        x = 0
        while x < width:
            if not row[x]:
                x += 1
                continue
            start = x
            while x < width and row[x]:
                x += 1
            end = x - 1
            overlaps = [label for ps, pe, label in previous if ps <= end and pe >= start]
            if overlaps:
                label = overlaps[0]
                for other in overlaps[1:]:
                    union(label, other)
            else:
                label = len(parent)
                parent.append(label)
            current.append((start, end, label))
            runs.append((y, start, end, label))
        previous = current

    if not runs:
        return gray
    area = np.zeros(len(parent), np.int64)
    for _, start, end, label in runs:
        area[find(label)] += end - start + 1
    keep = np.zeros(len(parent), bool)
    for label in range(len(parent)):
        keep[label] = area[find(label)] >= min_px
    out = np.zeros_like(ink)
    for y, start, end, label in runs:
        if keep[find(label)]:
            out[y, start:end + 1] = True
    return Image.fromarray(np.where(out, 0, 255).astype(np.uint8))


def rasterise(config: dict, work: Path) -> Image.Image:
    source = resolve_reference_path(config["source"], ROOT)
    if not source.exists():
        raise SystemExit(f"missing drawing {source}; mount/fetch reference-photos "
                         "(or set IRON_SKIES_REFERENCE_DIR; see docs/art/aircraft-references.md)")
    if source.suffix.lower() == ".svg":
        target = work / (source.stem + ".png")
        if not target.exists() or target.stat().st_mtime < source.stat().st_mtime:
            subprocess.run(
                ["magick", "-density", str(config.get("density", 600)),
                 "-background", "white", str(source), "-flatten",
                 "-colorspace", "gray", str(target)],
                check=True,
            )
        source = target
    image = Image.open(source).convert("L")
    scale = int(config.get("upsample", 1))
    if scale > 1:
        image = image.resize((image.width * scale, image.height * scale),
                             Image.Resampling.LANCZOS)
    threshold = int(config.get("threshold", 160))
    if config.get("close_px"):
        image = close_ink(image, float(config["close_px"]), threshold)
    if config.get("blob_min_px"):
        image = drop_small_blobs(image, int(config["blob_min_px"]), threshold)
    return image


def rotate_view(image: Image.Image, degrees: float,
                mask: bool = False) -> Image.Image:
    """Rotate a view about its own centre, filling the new corners with white.

    A published side elevation is sometimes drawn in the type's three-point
    ground attitude (nose high, tail down). Lofting that drawing puts the
    model's fuselage datum at the ground angle, so it cruises nose-high and the
    fin drops below the cabin roof. A view can carry `rotate_deg` to de-rotate
    it onto the fuselage datum before the silhouette is trimmed and scaled.

    PIL's positive angle is counter-clockwise. `mask=True` rotates a binary
    mask with a black fill and nearest-neighbour sampling. Zero (or an absent
    key) returns the input unchanged, so every existing drawing is
    byte-identical.
    """
    if not degrees:
        return image
    fill = 0 if mask else 255
    resample = Image.Resampling.NEAREST if mask else Image.Resampling.BICUBIC
    return image.rotate(float(degrees), resample=resample, expand=True,
                        fillcolor=fill)


def solid_mask(gray: Image.Image, crop: list[int], threshold: int,
               pad_white: bool = False, close_px: float = 0.0,
               rotate_deg: float = 0.0, open_px: float = 0.0) -> np.ndarray:
    """Flood the background from the crop border; everything else is aircraft.

    The border is always padded with **white**, never with the surrounding
    drawing. Copying the surrounding pixels looks harmless, but a dimension
    line or leader that happens to run through the 12 px pad seals the flood
    seed against the crop and every background region behind it is then
    counted as aircraft (the P-47 top view's wing came out rectangular this
    way). White padding also avoids PIL's black out-of-bounds fill when a crop
    touches the sheet edge, which broke the Bf 109 front view.
    """
    pad = 12
    x0, y0, x1, y1 = crop
    view = Image.new("L", (x1 - x0 + 2 * pad, y1 - y0 + 2 * pad), 255)
    left, top = max(0, x0), max(0, y0)
    right, bottom = min(gray.width, x1), min(gray.height, y1)
    region = gray.crop((left, top, right, bottom))
    if open_px > 0.0:
        # Remove thin annotation (dimension lines, leader lines, lettering)
        # from a general-arrangement line drawing while keeping the heavier
        # aircraft outline. Opening = erode ink then dilate it, in post-upsample
        # pixels. Use it only on the view whose drawing needs it; the same page's
        # side elevation is usually lofted without it.
        size = max(3, int(round(open_px)) | 1)
        region = region.filter(ImageFilter.MaxFilter(size)).filter(
            ImageFilter.MinFilter(size))
    if close_px > 0.0:
        # Close the *cropped view*, not the whole page: a view may need a large
        # radius to seal the wing/control-surface gaps, while the same radius
        # applied to the page would weld neighbouring views and their callouts
        # into one blob. Close before pasting into the white pad, otherwise the
        # closing swallows the pad and seals the flood seed.
        region = close_ink(region, close_px, threshold)
    view.paste(region, (pad + left - x0, pad + top - y0))
    # De-rotate about the view centre before the metric resample. The rotated
    # corners are white, so the flood seed stays clear and the bounding trim
    # below drops the margins.
    view = rotate_view(view, rotate_deg)
    ink = view.point(lambda v: 0 if v < threshold else 255).convert("RGB")
    ImageDraw.floodfill(ink, (1, 1), (255, 0, 0), thresh=10)
    rgb = np.asarray(ink)
    background = (rgb[..., 0] == 255) & (rgb[..., 1] == 0) & (rgb[..., 2] == 0)
    mask = ~background
    rows = np.where(mask.any(axis=1))[0]
    cols = np.where(mask.any(axis=0))[0]
    return mask[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]


def open_mask(mask: np.ndarray, open_px: float) -> np.ndarray:
    """Morphological opening of the finished silhouette, in post-upsample px.

    A thin general arrangement carries dimension lines and callouts *outside*
    the airframe. Erasing them from the ink before the flood fill
    (`views.<name>.open_px`) also erodes the drawing's own thin outline and can
    open a wing; opening the filled mask instead removes those thin strokes
    without touching the drawn outline, because the airframe body is tens of
    pixels thick everywhere.
    """
    if open_px <= 0.0:
        return mask
    size = max(3, int(round(open_px)) | 1)
    image = Image.fromarray((mask * 255).astype(np.uint8))
    image = image.filter(ImageFilter.MinFilter(size)).filter(ImageFilter.MaxFilter(size))
    return np.asarray(image) >= 128


def fill_holes(mask: np.ndarray) -> np.ndarray:
    """Fill background islands enclosed by the silhouette.

    A solid recognition-card silhouette carries white panel lines and
    fairing/glazing outlines inside the skin.  If one of those lines touches
    the outside through a scan gap, the flood fill reaches it and the saved
    mask has a hole.  The model is solid there, so the hole costs IoU for a
    drawing detail that is not background.  Flood the outside from the border
    and keep every unreached background pixel as aircraft.
    """
    h, w = mask.shape
    padded = np.zeros((h + 2, w + 2), bool)
    padded[1:-1, 1:-1] = mask
    image = Image.fromarray((padded * 255).astype("uint8")).copy()
    ImageDraw.floodfill(image, (0, 0), 128, thresh=0)
    arr = np.asarray(image)
    return mask | (arr[1:-1, 1:-1] == 0)



def erase_mask_regions(mask: np.ndarray, ppm: float,
                       regions_m: list[list[float]]) -> np.ndarray:
    """Clear rectangular regions of the finished mask, in canonical metres.

    Some plans draw a closed outline around a region that is open air on the
    real aircraft (the P-38's bay between the booms, behind the wing, is bounded
    by the wing, booms and tailplane and is crossed by two construction lines).
    The flood fill correctly sees an enclosed region and counts it as aircraft;
    this removes only the documented open bay, not the silhouette. The regions
    are (x0, y0, x1, y1) from the mask's top-left; absent key = unchanged.
    """
    out = mask.copy()
    h, w = out.shape
    for x0, y0, x1, y1 in regions_m:
        c0 = max(0, int(round(float(x0) * ppm)))
        c1 = min(w, int(round(float(x1) * ppm)))
        r0 = max(0, int(round(float(y0) * ppm)))
        r1 = min(h, int(round(float(y1) * ppm)))
        if c1 > c0 and r1 > r0:
            out[r0:r1, c0:c1] = False
    return out

def drop_small_mask_blobs(mask: np.ndarray, min_px: int) -> np.ndarray:
    """Drop mask islands smaller than min_px (post-upsample px).

    After the flood fill, every stroke of the drawing's lettering is its own
    mask island unless a dimension line happens to touch it. On a thin general
    arrangement the callout text sits in the open area around the airframe and
    inflates the mask (and can stretch its bounding box); the airframe itself is
    one component of hundreds of thousands of pixels. Components are 4-connected.
    """
    if min_px <= 0:
        return mask
    height, width = mask.shape
    seen = np.zeros_like(mask, bool)
    keep = np.zeros_like(mask, bool)
    stack: list[tuple[int, int]] = []
    for y0 in range(height):
        row = mask[y0]
        for x0 in np.flatnonzero(row & ~seen[y0]):
            if seen[y0, x0]:
                continue
            stack.append((y0, int(x0)))
            seen[y0, x0] = True
            pixels: list[tuple[int, int]] = []
            while stack:
                y, x = stack.pop()
                pixels.append((y, x))
                for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    ny, nx = y + dy, x + dx
                    if 0 <= ny < height and 0 <= nx < width and mask[ny, nx] and not seen[ny, nx]:
                        seen[ny, nx] = True
                        stack.append((ny, nx))
            if len(pixels) >= min_px:
                for p in pixels:
                    keep[p] = True
    return keep


def resample(mask: np.ndarray, width_px: int, height_px: int) -> np.ndarray:
    image = Image.fromarray((mask * 255).astype(np.uint8))
    image = image.resize((max(1, width_px), max(1, height_px)), Image.Resampling.LANCZOS)
    return np.asarray(image) >= 128


def apply_stretch(mask: np.ndarray, ppm: float, stretches: list[dict]) -> np.ndarray:
    """Insert length between stations (metres aft of the nose; nose is on the right)."""
    for stretch in sorted(stretches, key=lambda s: -s["from_m"]):
        width = mask.shape[1]
        a = width - int(round(stretch["to_m"] * ppm))
        b = width - int(round(stretch["from_m"] * ppm))
        add = int(round(stretch["add_m"] * ppm))
        segment = mask[:, a:b]
        grown = resample(segment, segment.shape[1] + add, segment.shape[0])
        mask = np.concatenate([mask[:, :a], grown, mask[:, b:]], axis=1)
    return mask


def post_crop_mask(mask: np.ndarray, spec: dict) -> np.ndarray:
    """Crop a canonical mask to a metric box (x0,y0,x1,y1) before resampling.

    Used for a recognition card whose drawn height is compressed: crop to the
    drawn fin-top-to-belly extent and let `span_m` stretch it to the published
    height (lesson 29). The box is in metres of the canonical view; absent key
    returns the mask unchanged.
    """
    if not spec.get("post_crop_m"):
        return mask
    cx0, cy0, cx1, cy1 = (float(v) for v in spec["post_crop_m"])
    mask_h, mask_w = mask.shape
    span_ref = float(spec["span_m"]) if "span_m" in spec else (
        spec["length_m"] * mask_h / max(1, mask_w))
    px0 = max(0, min(mask_w, int(round(cx0 / spec["length_m"] * mask_w))))
    px1 = max(0, min(mask_w, int(round(cx1 / spec["length_m"] * mask_w))))
    py0 = max(0, min(mask_h, int(round(cy0 / span_ref * mask_h))))
    py1 = max(0, min(mask_h, int(round(cy1 / span_ref * mask_h))))
    if px1 > px0 and py1 > py0:
        mask = mask[py0:py1, px0:px1]
    return mask


def extract_views(config: dict, ppm: float, work: Path) -> dict[str, np.ndarray]:
    views: dict[str, np.ndarray] = {}
    for name, spec in config["views"].items():
        source_config = dict(config)
        if "source" in spec:
            source_config["source"] = spec["source"]
        gray = rasterise(source_config, work)
        threshold = int(config.get("threshold", 160))
        rotate_deg = float(spec.get("rotate_deg", 0.0))
        if spec.get("silhouette_polygon"):
            # Hand-traced outer silhouette in native pixels. Use this when the
            # drawing's outline has gaps that the flood fill cannot seal without
            # also welding the callouts or closing real planform bays.
            silhouette = Image.new("L", gray.size, 255)
            scale = int(config.get("upsample", 1))
            ImageDraw.Draw(silhouette).polygon(
                [(float(p[0]) * scale, float(p[1]) * scale)
                 for p in spec["silhouette_polygon"]], fill=0)
            mask = np.asarray(silhouette.crop(tuple(spec["crop"]))) < 128
            if rotate_deg:
                mask = np.asarray(rotate_view(
                    Image.fromarray((mask * 255).astype(np.uint8)), rotate_deg,
                    mask=True)) >= 128
        else:
            mask = solid_mask(gray, spec["crop"], threshold,
                              pad_white=bool(spec.get("pad_white", False)),
                              close_px=float(spec.get("close_px", 0.0)),
                              rotate_deg=rotate_deg,
                              open_px=float(spec.get("open_px", 0.0)))
        if spec.get("rotate"):
            mask = np.rot90(mask, k=int(spec["rotate"]) // 90)
        if spec.get("flip_x"):
            mask = mask[:, ::-1]
        if spec.get("flip_y"):
            mask = mask[::-1, :]
        mask = open_mask(mask, float(spec.get("open_mask_px", 0.0)))
        mask = drop_small_mask_blobs(mask, int(spec.get("mask_blob_min_px", 0)))
        if spec.get("fill_holes"):
            mask = fill_holes(mask)
        # Re-trim after dropping annotation islands. `solid_mask` trims to *any*
        # ink, so a callout, neighbouring view or stray glyph outside the
        # airframe still sets the metric frame (lesson 24). Dropping the
        # island and then re-trimming makes the airframe's own extreme points
        # the frame. Absent `mask_blob_min_px` the mask is unchanged.
        if spec.get("mask_blob_min_px"):
            rows = np.where(mask.any(axis=1))[0]
            cols = np.where(mask.any(axis=0))[0]
            if len(rows) and len(cols):
                mask = mask[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]
        # Optional metric crop of the finished canonical mask. A recognition
        # card can be vertically compressed (lesson 29); cropping to the
        # *drawn* span and then stretching it to the published span restores
        # the aspect ratio. The box is in metres of the canonical view before
        # the final metric resample.
        mask = post_crop_mask(mask, spec)
        height_px, width_px = mask.shape
        if name == "front":
            sx = spec["span_m"] / width_px
            sy = sx
        else:
            sx = spec["length_m"] / width_px
            sy = spec["span_m"] / height_px if "span_m" in spec else sx
        mask = resample(mask, int(round(width_px * sx * ppm)),
                        int(round(height_px * sy * ppm)))
        if spec.get("mask_erase_m"):
            # the regions are canonical metres, so clear them after the metric
            # resample (before it the mask is still at the drawing's pixel scale)
            mask = erase_mask_regions(mask, ppm, spec["mask_erase_m"])
        # `stretch` moves length between two stations to turn the drawing's
        # variant into the target one. A view can override it with its own
        # `stretch` list (an empty list means "none"), because two views of a
        # type can come from two drawings of two variants (lesson 20): the
        # side may already be drawn as the target while the plan is an earlier
        # block that needs its nose and aft plug inserted.
        stretch = spec["stretch"] if "stretch" in spec else config.get("stretch")
        if name != "front" and stretch:
            mask = apply_stretch(mask, ppm, stretch)
        views[name] = mask
    return views


def runs(column: np.ndarray) -> list[tuple[int, int]]:
    """Inclusive [start, end] index runs of True values."""
    padded = np.concatenate([[False], column, [False]])
    edges = np.flatnonzero(padded[1:] != padded[:-1])
    return [(int(edges[i]), int(edges[i + 1] - 1)) for i in range(0, len(edges), 2)]


def side_profile(mask: np.ndarray, ppm: float, step_m: float) -> dict:
    height, width = mask.shape
    centre_row = 0.5 * height
    columns = []
    s = 0.0
    while s * ppm < width:
        col = width - 1 - int(round(s * ppm))
        filled = np.flatnonzero(mask[:, max(col, 0)])
        if len(filled):
            columns.append({
                "s": round(s, 3),
                "top": round((centre_row - filled[0]) / ppm, 4),
                "bottom": round((centre_row - filled[-1] - 1) / ppm, 4),
                "runs": [[round((centre_row - a) / ppm, 4), round((centre_row - b - 1) / ppm, 4)]
                         for a, b in runs(mask[:, max(col, 0)])],
            })
        s += step_m
    # Lengthwise extents per height (fin/rudder outline), s aft of the nose tip.
    rows = []
    for row in range(0, height, max(1, int(round(0.5 * step_m * ppm)))):
        filled = np.flatnonzero(mask[row])
        if not len(filled):
            continue
        rows.append({
            "z": round((centre_row - row - 0.5) / ppm, 4),
            "runs": [[round((width - 1 - b) / ppm, 4), round((width - 1 - a) / ppm, 4)]
                     for a, b in runs(mask[row])],
        })
    return {"columns": columns, "rows": rows}


def plan_profile(mask: np.ndarray, ppm: float, step_m: float) -> dict:
    height, width = mask.shape
    centre_row = 0.5 * height
    stations = []
    s = 0.0
    while s * ppm < width:
        col = width - 1 - int(round(s * ppm))
        filled = np.flatnonzero(mask[:, max(col, 0)])
        if len(filled):
            stations.append({
                "s": round(s, 3),
                "half_width": round(0.5 * (filled[-1] + 1 - filled[0]) / ppm, 4),
                "runs": [[round((centre_row - a) / ppm, 4), round((centre_row - b - 1) / ppm, 4)]
                         for a, b in runs(mask[:, max(col, 0)])],
            })
        s += step_m
    # Chordwise extents per span station: leading edge = first filled column from the
    # nose (right), trailing edge = last, both in metres aft of the nose tip.
    spanwise = []
    for row in range(0, height, max(1, int(round(step_m * ppm)))):
        filled = np.flatnonzero(mask[row])
        if not len(filled):
            continue
        spanwise.append({
            "x": round((centre_row - row - 0.5) / ppm, 4),
            "runs": [[round((width - 1 - b) / ppm, 4), round((width - 1 - a) / ppm, 4)]
                     for a, b in runs(mask[row])],
        })
    return {"stations": stations, "spanwise": spanwise}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--aircraft", required=True)
    parser.add_argument("--ppm", type=float, default=DEFAULT_PPM)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--step", type=float, default=0.05,
                        help="profile station spacing in metres")
    parser.add_argument("--profiles", action="store_true",
                        help="also write art/aircraft/<id>/profiles.json")
    args = parser.parse_args()

    config = load_config(args.aircraft)
    out = args.out or ROOT / "build" / "blueprint" / args.aircraft
    out.mkdir(parents=True, exist_ok=True)
    views = extract_views(config, args.ppm, out)

    record = {"aircraft": args.aircraft, "ppm": args.ppm, "license": config["license"],
              "source": config["source"], "views": {}}
    if score_hide_names(config):
        record["score_hide"] = score_hide_names(config)
    if config.get("show_gear"):
        # Fixed-gear types are part of the drawing's own silhouette; the model
        # must render its gear when the score is compared with the mask.
        record["show_gear"] = True
    for name, mask in views.items():
        path = out / f"{args.aircraft}-{name}.png"
        Image.fromarray((mask * 255).astype(np.uint8)).save(path)
        record["views"][name] = {
            "file": str(path),
            "width_m": round(mask.shape[1] / args.ppm, 4),
            "height_m": round(mask.shape[0] / args.ppm, 4),
        }
        for key in ("exclude_m", "tolerance_m", "score_half"):
            if key in config["views"][name]:
                value = config["views"][name][key]
                record["views"][name][key] = float(value) if key != "score_half" else value
        if config["views"][name].get("exclude_regions_m"):
            record["views"][name]["exclude_regions_m"] = config["views"][name]["exclude_regions_m"]
        if config["views"][name].get("mask_erase_m"):
            record["views"][name]["mask_erase_m"] = config["views"][name]["mask_erase_m"]
        if config["views"][name].get("rotate_deg"):
            record["views"][name]["rotate_deg"] = float(config["views"][name]["rotate_deg"])
            record["views"][name]["rotate_applied"] = True
        print(f"{name}: {mask.shape[1] / args.ppm:.3f} x {mask.shape[0] / args.ppm:.3f} m -> {path}")
    (out / f"{args.aircraft}-blueprint.json").write_text(json.dumps(record, indent=2) + "\n")

    if args.profiles:
        profiles = {
            "aircraft": args.aircraft,
            "note": "Generated by tools/blueprint_extract.py; s = metres aft of the "
                    "nose tip, z/x in metres from the view centre line.",
            "source": config["source"],
            "license": config["license"],
            "step_m": args.step,
        }
        if "side" in views:
            profiles["side"] = side_profile(views["side"], args.ppm, args.step)
        if "top" in views:
            profiles["top"] = plan_profile(views["top"], args.ppm, args.step)
        path = ROOT / "art" / "aircraft" / args.aircraft / "profiles.json"
        path.write_text(json.dumps(profiles, separators=(",", ":")) + "\n")
        print(f"profiles -> {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
