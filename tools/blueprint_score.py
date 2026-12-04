#!/usr/bin/env python3
"""Score an aircraft model's silhouettes against its blueprint masks.

Renders the shipped LOD0 orthographically (gear up, propeller blades hidden;
a fixed-gear type opts into `show_gear` in `blueprint.json`), aligns each view
with the matching blueprint mask from `blueprint_extract.py` by the best
integer translation, and reports:

  * IoU — intersection over union of the two silhouettes;
  * outline error — mean and 95th-percentile distance (cm) between the upper and
    lower envelopes of the two silhouettes, column by column.

It also writes an overlay per view (grey = both, red = drawing only, blue = model
only) so the difference can be read at a glance. This replaces judging shape from
screenshots: a geometry change is accepted when the numbers improve and pass the
thresholds in docs/specs/0006-blueprint-driven-aircraft.md.

Usage:
    python3 tools/blueprint_extract.py --aircraft spitfire-mk9
    python3 tools/blueprint_score.py --aircraft spitfire-mk9 [--json out.json]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import blueprint_extract as blueprint  # noqa: E402


def render_model(aircraft: str, glb: Path, ppm: float, out: Path,
                 views: list[str], hide_names: list[str] | None = None,
                 show_gear: bool = False) -> dict:
    command = [
        "blender", "--background", "--threads", "6", "--python",
        str(ROOT / "tools" / "blender" / "render_silhouette.py"), "--",
        "--glb", str(glb), "--out", str(out), "--prefix", f"{aircraft}-model",
        "--ppm", str(ppm), "--views", ",".join(views), "--hide-blades",
        "--margin", "0.04",
    ]
    for name in hide_names or []:
        command.extend(["--hide-name", name])
    if show_gear:
        # Fixed-gear types (the Ju 52, a glider) carry the gear in the drawn
        # silhouette; every retractable-gear type keeps the default gear-up
        # render, so the existing scores are unchanged.
        command.append("--show-gear")
    subprocess.run(
        command,
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    return json.loads((out / f"{aircraft}-model-silhouette.json").read_text())


def model_mask(path: Path, view: str) -> np.ndarray:
    alpha = np.asarray(Image.open(path).convert("RGBA"))[..., 3] > 127
    if view == "top":
        # Rendered nose-up with +X to the right; canonical is nose-right, +X on top.
        alpha = np.rot90(alpha, k=-1)[::-1, :]
    rows = np.flatnonzero(alpha.any(axis=1))
    cols = np.flatnonzero(alpha.any(axis=0))
    return alpha[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]


def rescale(mask: np.ndarray, factor: float) -> np.ndarray:
    if abs(factor - 1.0) < 1e-6:
        return mask
    image = Image.fromarray((mask * 255).astype(np.uint8))
    size = (max(1, round(mask.shape[1] * factor)), max(1, round(mask.shape[0] * factor)))
    return np.asarray(image.resize(size, Image.Resampling.LANCZOS)) >= 128


def place(a: np.ndarray, b: np.ndarray, dy: int, dx: int) -> tuple[np.ndarray, np.ndarray]:
    """Put a and b on a shared canvas with b shifted by (dy, dx) from a's centre."""
    h = max(a.shape[0], b.shape[0]) + 2 * abs(dy) + 4
    w = max(a.shape[1], b.shape[1]) + 2 * abs(dx) + 4
    ca = np.zeros((h, w), bool)
    cb = np.zeros((h, w), bool)
    ay = (h - a.shape[0]) // 2
    ax = (w - a.shape[1]) // 2
    by = (h - b.shape[0]) // 2 + dy
    bx = (w - b.shape[1]) // 2 + dx
    ca[ay:ay + a.shape[0], ax:ax + a.shape[1]] = a
    cb[by:by + b.shape[0], bx:bx + b.shape[1]] = b
    return ca, cb


def iou(a: np.ndarray, b: np.ndarray) -> float:
    union = np.logical_or(a, b).sum()
    return float(np.logical_and(a, b).sum() / union) if union else 0.0


def best_alignment(ref: np.ndarray, model: np.ndarray, search: int) -> tuple[int, int, float]:
    best = (0, 0, -1.0)
    for step in (8, 2, 1):
        cy, cx = best[0], best[1]
        span = search if step == 8 else step * 4
        for dy in range(cy - span, cy + span + 1, step):
            for dx in range(cx - span, cx + span + 1, step):
                score = iou(*place(ref, model, dy, dx))
                if score > best[2]:
                    best = (dy, dx, score)
    return best


def envelope_error(a: np.ndarray, b: np.ndarray, ppm: float) -> tuple[float, float]:
    errors = []
    for col in range(a.shape[1]):
        ra = np.flatnonzero(a[:, col])
        rb = np.flatnonzero(b[:, col])
        if len(ra) and len(rb):
            errors.append(abs(int(ra[0]) - int(rb[0])))
            errors.append(abs(int(ra[-1]) - int(rb[-1])))
        elif len(ra) or len(rb):
            errors.append(int(len(ra) or len(rb)) // 2)
    if not errors:
        return 0.0, 0.0
    values = np.asarray(errors, float) / ppm * 100.0
    return float(values.mean()), float(np.percentile(values, 95))


def dilate(mask: np.ndarray, radius_px: int) -> np.ndarray:
    if radius_px <= 0:
        return mask
    from PIL import ImageFilter
    image = Image.fromarray((mask * 255).astype(np.uint8))
    image = image.filter(ImageFilter.MaxFilter(2 * radius_px + 1))
    return np.asarray(image) >= 128


def tolerant_iou(a: np.ndarray, b: np.ndarray, radius_px: int) -> float:
    """IoU where each mask may lie within radius_px of the other (thin-line drawings)."""
    da, db = dilate(a, radius_px), dilate(b, radius_px)
    matched = int(np.logical_and(a, db).sum() + np.logical_and(b, da).sum())
    total = int(a.sum() + b.sum())
    return matched / total if total else 0.0


def overlay(ref: np.ndarray, model: np.ndarray, path: Path) -> None:
    image = np.full(ref.shape + (3,), 255, np.uint8)
    image[ref & model] = (150, 150, 150)
    image[ref & ~model] = (220, 40, 40)
    image[model & ~ref] = (40, 90, 220)
    Image.fromarray(image).save(path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--aircraft", required=True)
    parser.add_argument("--glb", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--search", type=float, default=0.6,
                        help="alignment search radius in metres")
    parser.add_argument("--json", type=Path, help="write the scores here")
    args = parser.parse_args()

    out = args.out or ROOT / "build" / "blueprint" / args.aircraft
    record_path = out / f"{args.aircraft}-blueprint.json"
    if not record_path.exists():
        raise SystemExit(f"run tools/blueprint_extract.py --aircraft {args.aircraft} first")
    record = json.loads(record_path.read_text())
    ppm = float(record["ppm"])
    glb = args.glb or ROOT / "game" / "assets" / "aircraft" / args.aircraft / "model" / f"{args.aircraft}_lod0.glb"
    views = [name for name in ("side", "top", "front") if name in record["views"]]
    hidden = record.get("score_hide", [])
    rendered = render_model(args.aircraft, glb, ppm, out, views, hidden,
                            show_gear=bool(record.get("show_gear")))

    scores = {"aircraft": args.aircraft, "glb": str(glb.relative_to(ROOT) if glb.is_relative_to(ROOT) else glb), "views": {}}
    if hidden:
        scores["score_hide"] = hidden
    for view, info in record["views"].items():
        if view not in rendered["views"]:
            continue
        ref = np.asarray(Image.open(info["file"])) >= 128
        # A view drawn in the three-point attitude can be de-rotated by the
        # extractor (`rotate_deg`); the stored mask is then already level. If a
        # mask was written unrotated, apply the same rotation here so the score
        # matches the model's fuselage datum. Absent key = no change.
        rotate_deg = float(info.get("rotate_deg", 0.0))
        if rotate_deg and not info.get("rotate_applied", False):
            ref = np.asarray(blueprint.rotate_view(
                Image.fromarray((ref * 255).astype(np.uint8)), rotate_deg,
                mask=True)) >= 128
        model = model_mask(Path(rendered["views"][view]["file"]), view)
        model = rescale(model, ppm / float(rendered["views"][view]["pixels_per_metre"]))
        exclude_m = float(info.get("exclude_m", 0.0))

        def outside_band(mask: np.ndarray) -> np.ndarray:
            centre = mask.shape[1] // 2
            half = int(round(exclude_m * ppm))
            band = np.ones(mask.shape[1], bool)
            band[max(0, centre - half):centre + half] = False
            return mask & band

        ref_align, model_align = ref, model
        if exclude_m > 0.0:
            # Front views are scored outside a central band: the drawing shows the
            # propeller disc/gear down and the model renders them hidden, so only
            # the outer wings (dihedral, wing height) and nacelles are comparable.
            ref_align, model_align = outside_band(ref), outside_band(model)
        dy, dx, score = best_alignment(ref_align, model_align, int(args.search * ppm))

        # Raw IoU before any exclude_regions band, so the report can show both
        # the unbanded and the banded figure. The front-view central band
        # (`exclude_m`) is a structural exclusion and is kept in both.
        a_raw, b_raw = place(ref, model, dy, dx)
        if exclude_m > 0.0:
            a_raw, b_raw = outside_band(a_raw), outside_band(b_raw)
        raw_score = iou(a_raw, b_raw)

        # Variant bands: a drawing of a different canopy/engine variant can be
        # scored over the unchanged airframe by excluding the documented region
        # from both silhouettes. The region is in drawing-mask metres from the
        # top-left; the model is shifted by the alignment (dx, dy).
        for region in info.get("exclude_regions_m", []):
            x0, y0, x1, y1 = (int(round(v * ppm)) for v in region)
            ref[y0:y1, x0:x1] = False
            model[y0 - dy:y1 - dy, x0 - dx:x1 - dx] = False

        a, b = place(ref, model, dy, dx)
        if exclude_m > 0.0:
            a, b = outside_band(a), outside_band(b)
        score_half = info.get("score_half")
        if score_half in ("left", "right"):
            centre = a.shape[1] // 2
            if score_half == "right":
                a[:, :centre] = False
                b[:, :centre] = False
            else:
                a[:, centre:] = False
                b[:, centre:] = False
        tolerance_m = float(info.get("tolerance_m", 0.0))
        if tolerance_m > 0.0:
            score = tolerant_iou(a, b, int(round(tolerance_m * ppm)))
        else:
            score = iou(a, b)
        mean_cm, p95_cm = envelope_error(a, b, ppm)
        overlay(a, b, out / f"{args.aircraft}-overlay-{view}.png")
        scores["views"][view] = {
            "iou": round(score, 4),
            "raw_iou": round(raw_score, 4),
            "exclude_m": exclude_m,
            "tolerance_m": tolerance_m,
            "score_half": score_half,
            "rotate_deg": rotate_deg,
            "outline_mean_cm": round(mean_cm, 1),
            "outline_p95_cm": round(p95_cm, 1),
            "offset_m": [round(dx / ppm, 3), round(-dy / ppm, 3)],
            "model_size_m": [round(model.shape[1] / ppm, 3), round(model.shape[0] / ppm, 3)],
            "drawing_size_m": [round(ref.shape[1] / ppm, 3), round(ref.shape[0] / ppm, 3)],
        }
        label = []
        if exclude_m > 0.0:
            label.append(f"excl. ±{exclude_m:.1f} m")
        if tolerance_m > 0.0:
            label.append(f"tol ±{tolerance_m*100:.0f} cm")
        if score_half:
            label.append(f"{score_half} half")
        suffix = f" ({', '.join(label)})" if label else ""
        print(f"{args.aircraft} {view:5s} IoU {score:.3f}{suffix}  outline mean {mean_cm:5.1f} cm"
              f"  p95 {p95_cm:5.1f} cm  model {model.shape[1] / ppm:.2f}x{model.shape[0] / ppm:.2f} m"
              f"  drawing {ref.shape[1] / ppm:.2f}x{ref.shape[0] / ppm:.2f} m")
    if args.json:
        args.json.write_text(json.dumps(scores, indent=2) + "\n")


if __name__ == "__main__":
    main()
