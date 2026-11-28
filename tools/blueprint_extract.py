#!/usr/bin/env python3
"""Turn a public-domain/CC0 3-view drawing into metric silhouette masks and profiles.

The aircraft builders used to carry hand-guessed station tables, which is why the
models drifted from the real shapes. This tool makes the drawing the source of
truth instead: each view of the drawing is cropped, flood-filled into a solid
silhouette, put into a canonical orientation and resampled to a fixed metric scale.
From those masks it writes the outline curves the builders loft from.

Config (`art/aircraft/<id>/blueprint.json`, committed):

    {
      "source": "reference-photos/<id>/blueprints/<file>.svg",   # git-ignored
      "license": "CC0", "density": 600,
      "views": {
        "side": {"crop": [x0, y0, x1, y1], "flip_x": true,
                 "length_m": 9.12, "height_from": "length"},
        "top":  {"crop": [...], "flip_x": true, "length_m": 9.12, "span_m": 11.23}
      },
      "stretch": [{"from_m": 0.55, "to_m": 1.95, "add_m": 0.35}]   # optional
    }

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
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PPM = 100.0


def load_config(aircraft: str) -> dict:
    path = ROOT / "art" / "aircraft" / aircraft / "blueprint.json"
    return json.loads(path.read_text(encoding="utf-8"))


def rasterise(config: dict, work: Path) -> Image.Image:
    source = ROOT / config["source"]
    if not source.exists():
        raise SystemExit(f"missing drawing {source}; fetch it first (see "
                         "docs/art/aircraft-references.md)")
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
    return Image.open(source).convert("L")


def solid_mask(gray: Image.Image, crop: list[int], threshold: int) -> np.ndarray:
    """Flood the background from the crop border; everything else is aircraft."""
    pad = 12
    x0, y0, x1, y1 = crop
    view = gray.crop((x0 - pad, y0 - pad, x1 + pad, y1 + pad))
    ink = view.point(lambda v: 0 if v < threshold else 255).convert("RGB")
    ImageDraw.floodfill(ink, (1, 1), (255, 0, 0), thresh=10)
    rgb = np.asarray(ink)
    background = (rgb[..., 0] == 255) & (rgb[..., 1] == 0) & (rgb[..., 2] == 0)
    mask = ~background
    rows = np.where(mask.any(axis=1))[0]
    cols = np.where(mask.any(axis=0))[0]
    return mask[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]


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


def extract_views(config: dict, ppm: float, work: Path) -> dict[str, np.ndarray]:
    gray = rasterise(config, work)
    threshold = int(config.get("threshold", 160))
    views: dict[str, np.ndarray] = {}
    for name, spec in config["views"].items():
        mask = solid_mask(gray, spec["crop"], threshold)
        if spec.get("rotate"):
            mask = np.rot90(mask, k=int(spec["rotate"]) // 90)
        if spec.get("flip_x"):
            mask = mask[:, ::-1]
        if spec.get("flip_y"):
            mask = mask[::-1, :]
        height_px, width_px = mask.shape
        if name == "front":
            sx = spec["span_m"] / width_px
            sy = sx
        else:
            sx = spec["length_m"] / width_px
            sy = spec["span_m"] / height_px if "span_m" in spec else sx
        mask = resample(mask, int(round(width_px * sx * ppm)),
                        int(round(height_px * sy * ppm)))
        if name != "front" and config.get("stretch"):
            mask = apply_stretch(mask, ppm, config["stretch"])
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
    for name, mask in views.items():
        path = out / f"{args.aircraft}-{name}.png"
        Image.fromarray((mask * 255).astype(np.uint8)).save(path)
        record["views"][name] = {
            "file": str(path),
            "width_m": round(mask.shape[1] / args.ppm, 4),
            "height_m": round(mask.shape[0] / args.ppm, 4),
        }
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
