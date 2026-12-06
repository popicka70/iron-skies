#!/usr/bin/env python3
"""Measure how seamlessly structure LODs hand over (spec 0009 "Level of detail").

The game's ``--lod-pair`` capture writes two pixel-identical frames of one pose:
``<name>.png`` (normal) and ``<name>-lod.png`` (structure LOD debug tint: cyan =
instanced L0/L1 buildings, amber = fading-in instanced geometry, magenta = merged L2
block prisms). The tint frame is only a mask; all colours are read from the normal
frame.

Fog and aerial perspective change colour with distance, so near buildings and merged
blocks are only compared where they share screen rows: in the 4-6 km handover band
both are present in the same rows at the same distance. For each 8 px row strip that
holds enough pixels of both, the script compares the mean CIELAB colour of the two
classes and reports the area-weighted colour difference (dE76), lightness (dL) and
chroma (dC) offsets, plus the structure coverage on either side of the band (how much
built-up area survives the change to merged prisms).

With ``--reference`` the capture also renders ``<name>-ref.png`` (and its ``-ref-lod``
mask): the same frozen pose with ``--lod-reference``, where instanced buildings reach
~10 km, so the near part of the merged band draws as the buildings it stands in for.
That is the ground truth the merged band should reproduce. Only pixels that are merged
in the normal frame and not merged in the reference are compared: ``ref_dE``/``ref_dL``/
``ref_dC`` on those prism pixels, and ``band_dE``/``band_dL`` on them dilated by 6 px
(blocks plus the ground between them, i.e. the overall impression at that distance).

Usage:
  python3 tools/check_lod_continuity.py analyse <name>.png [...]
  python3 tools/check_lod_continuity.py capture --out DIR [--pose NAME ...]
  python3 tools/check_lod_continuity.py capture --out DIR --analyse [--reference]

``capture`` runs the windowed game (GPU lock, isolated XDG_DATA_HOME) for each pose.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]

# Standard review poses (flat europe-1944 theatre). The camera is fixed at the spawn
# point and aimed at the ground ``look`` metres ahead, inside the 4-6 km handover band.
POSES: dict[str, dict[str, float]] = {
    "caen": {"lat": 49.150, "lon": -0.360, "alt": 600.0, "heading": 0.0, "look": 4500.0},
    "rouen": {"lat": 49.400, "lon": 1.080, "alt": 700.0, "heading": 0.0, "look": 4500.0},
    "paris": {"lat": 48.800, "lon": 2.340, "alt": 1500.0, "heading": 0.0, "look": 4000.0},
    "bayeux": {"lat": 49.250, "lon": -0.700, "alt": 450.0, "heading": 0.0, "look": 4500.0},
}

STRIP_PX = 8
MIN_PIXELS = 25          # per class per strip (after erosion)
CHANGED = 0.06           # min RGB difference (0..1) between the frames to count as structure
MIN_SAT = 0.22           # tinted pixels keep this saturation even through fog


@dataclass
class StripResult:
    row: int
    near_px: int
    merged_px: int
    d_e: float
    d_l: float
    d_c: float


def srgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    """sRGB (0..1, ...x3) to CIELAB (D65)."""
    c = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    m = np.array([[0.4124, 0.3576, 0.1805],
                  [0.2126, 0.7152, 0.0722],
                  [0.0193, 0.1192, 0.9505]])
    xyz = c @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 216 / 24389, np.cbrt(xyz), (24389 / 27 * xyz + 16) / 116)
    lab = np.stack([116 * f[..., 1] - 16,
                    500 * (f[..., 0] - f[..., 1]),
                    200 * (f[..., 1] - f[..., 2])], axis=-1)
    return lab


def hue_sat(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Vectorised HSV hue (degrees) and saturation of sRGB pixels (...x3, 0..1)."""
    mx = rgb.max(axis=-1)
    mn = rgb.min(axis=-1)
    delta = mx - mn
    sat = np.where(mx > 0, delta / np.maximum(mx, 1e-9), 0.0)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    safe = np.maximum(delta, 1e-9)
    hue = np.where(mx == r, ((g - b) / safe) % 6.0,
                   np.where(mx == g, (b - r) / safe + 2.0, (r - g) / safe + 4.0)) * 60.0
    return np.where(delta > 0, hue, 0.0), sat


def classify(normal: np.ndarray, tinted: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Masks of instanced (cyan/amber) and merged (magenta) structure pixels."""
    changed = np.abs(tinted - normal).max(axis=-1) > CHANGED
    hue, sat = hue_sat(tinted)
    ok = changed & (sat > MIN_SAT)
    merged = ok & (hue > 285) & (hue < 345)
    near = ok & (((hue > 165) & (hue < 215)) | ((hue > 10) & (hue < 50)))
    # Anti-aliasing bleeds the tint into the neighbouring ground pixels; merged prisms
    # are only a few pixels wide in the handover band, so a fringe of ground pixels would
    # pull their mean toward the terrain. Keep only pixels whose 4-neighbours share the class.
    return erode(near), erode(merged)


def erode(mask: np.ndarray) -> np.ndarray:
    core = mask.copy()
    core[1:, :] &= mask[:-1, :]
    core[:-1, :] &= mask[1:, :]
    core[:, 1:] &= mask[:, :-1]
    core[:, :-1] &= mask[:, 1:]
    return core


def dilate(mask: np.ndarray, steps: int) -> np.ndarray:
    out = mask.copy()
    for _ in range(steps):
        grown = out.copy()
        grown[1:] |= out[:-1]
        grown[:-1] |= out[1:]
        grown[:, 1:] |= out[:, :-1]
        grown[:, :-1] |= out[:, 1:]
        out = grown
    return out


def compare_lab(lab: np.ndarray, ref_lab: np.ndarray, mask: np.ndarray) -> tuple[float, float, float]:
    a = ref_lab[mask].mean(axis=0)
    b = lab[mask].mean(axis=0)
    return (float(np.linalg.norm(b - a)), float(b[0] - a[0]),
            float(np.hypot(b[1], b[2]) - np.hypot(a[1], a[2])))


def analyse(path: Path) -> dict:
    debug_path = path.with_name(path.stem + "-lod.png")
    normal = np.asarray(Image.open(path).convert("RGB"), dtype=np.float64) / 255.0
    tinted = np.asarray(Image.open(debug_path).convert("RGB"), dtype=np.float64) / 255.0
    near, merged = classify(normal, tinted)
    lab = srgb_to_lab(normal)
    height = normal.shape[0]

    strips: list[StripResult] = []
    coverage = []
    for top in range(0, height - STRIP_PX + 1, STRIP_PX):
        n = near[top:top + STRIP_PX]
        m = merged[top:top + STRIP_PX]
        coverage.append((top, n.mean(), m.mean()))
        if n.sum() < MIN_PIXELS or m.sum() < MIN_PIXELS:
            continue
        block = lab[top:top + STRIP_PX]
        a = block[n].mean(axis=0)
        b = block[m].mean(axis=0)
        ca, cb = np.hypot(a[1], a[2]), np.hypot(b[1], b[2])
        strips.append(StripResult(top, int(n.sum()), int(m.sum()),
                                  float(np.linalg.norm(a - b)), float(b[0] - a[0]),
                                  float(cb - ca)))

    result: dict = {"image": str(path), "near_px": int(near.sum()), "merged_px": int(merged.sum()),
                    "handover_strips": len(strips)}
    if near.any():
        result["near_lab"] = [round(float(v), 1) for v in lab[near].mean(axis=0)]
    if merged.any():
        result["merged_lab"] = [round(float(v), 1) for v in lab[merged].mean(axis=0)]
    if strips:
        w = np.array([min(s.near_px, s.merged_px) for s in strips], dtype=np.float64)
        result["dE"] = round(float(np.average([s.d_e for s in strips], weights=w)), 2)
        result["dL"] = round(float(np.average([s.d_l for s in strips], weights=w)), 2)
        result["dC"] = round(float(np.average([s.d_c for s in strips], weights=w)), 2)

    ref_path = path.with_name(path.stem + "-ref.png")
    if ref_path.exists() and merged.sum() >= MIN_PIXELS:
        ref = np.asarray(Image.open(ref_path).convert("RGB"), dtype=np.float64) / 255.0
        ref_tint = np.asarray(Image.open(ref_path.with_name(ref_path.stem + "-lod.png"))
                              .convert("RGB"), dtype=np.float64) / 255.0
        _, ref_merged = classify(ref, ref_tint)
        ref_lab = srgb_to_lab(ref)
        compared = merged & ~dilate(ref_merged, 2)
        result["ref_px"] = int(compared.sum())
    if ref_path.exists() and result.get("ref_px", 0) >= MIN_PIXELS:
        d_e, d_l, d_c = compare_lab(lab, ref_lab, compared)
        result.update(ref_dE=round(d_e, 2), ref_dL=round(d_l, 2), ref_dC=round(d_c, 2))
        band = dilate(compared, 6) & ~near & ~dilate(ref_merged, 2)
        d_e, d_l, _ = compare_lab(lab, ref_lab, band)
        result.update(band_dE=round(d_e, 2), band_dL=round(d_l, 2))

    # Coverage across the band: the structure fraction of the nearest five strips where
    # merged prisms dominate vs the farthest five where instanced buildings dominate.
    near_rows = [c for c in coverage if c[1] > 3 * c[2] and c[1] > 0.01]
    merged_rows = [c for c in coverage if c[2] > 3 * c[1] and c[2] > 0.01]
    if near_rows and merged_rows:
        # Screen rows grow downward = nearer; "farthest near" = smallest row index.
        far_near = sorted(near_rows, key=lambda c: c[0])[:5]
        near_merged = sorted(merged_rows, key=lambda c: -c[0])[:5]
        cov_near = float(np.mean([c[1] for c in far_near]))
        cov_merged = float(np.mean([c[2] for c in near_merged]))
        result["coverage_near"] = round(cov_near, 3)
        result["coverage_merged"] = round(cov_merged, 3)
        result["coverage_ratio"] = round(cov_merged / cov_near, 2) if cov_near > 0 else None
    return result


def capture(out: Path, poses: list[str], delay: int, reference: bool = False) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    xdg = Path(os.environ.get("IRON_SKIES_XDG", Path.home() / ".cache/iron-skies/lod-check/xdg"))
    xdg.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, XDG_DATA_HOME=str(xdg))
    shots = []
    for name in poses:
        pose = POSES[name]
        shot = out / f"{name}.png"
        cmd = ["flock", "/tmp/iron-skies-gpu.lock", "godot", "--path", str(ROOT / "game"), "--",
               "--theatre", "europe-1944", "--air-start", "--autopilot", "--bandits", "0",
               "--no-hud", "--spawn-lat", str(pose["lat"]), "--spawn-lon", str(pose["lon"]),
               "--altitude", str(pose["alt"]), "--heading", str(pose["heading"]),
               "--screenshot", str(shot), "--screenshot-delay", str(delay), "--lod-pair",
               "--screenshot-look", f"{pose['heading']},{pose['look']}"]
        runs = [(cmd, out / f"{name}.log", shot)]
        if reference:
            ref = out / f"{name}-ref.png"
            ref_cmd = [ref if arg == str(shot) else arg for arg in cmd]
            runs.append(([str(a) for a in ref_cmd] + ["--lod-reference"], out / f"{name}-ref.log", ref))
        ok = True
        for run_cmd, log, image in runs:
            with log.open("w") as handle:
                rc = subprocess.run(run_cmd, env=env, stdout=handle, stderr=subprocess.STDOUT,
                                    timeout=600).returncode
            if rc != 0 or not image.exists():
                print(f"{name}: capture failed (exit {rc}), see {log}", file=sys.stderr)
                ok = False
                break
        if ok:
            shots.append(shot)
    return shots


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    a = sub.add_parser("analyse", help="analyse existing --lod-pair captures")
    a.add_argument("images", nargs="+", type=Path)
    c = sub.add_parser("capture", help="capture the standard poses (windowed, GPU lock)")
    c.add_argument("--out", type=Path, required=True)
    c.add_argument("--pose", action="append", choices=sorted(POSES))
    c.add_argument("--delay", type=int, default=14, help="seconds of flight before the capture")
    c.add_argument("--analyse", action="store_true")
    c.add_argument("--reference", action="store_true",
                   help="also capture the all-instanced --lod-reference frame")
    args = parser.parse_args()

    if args.command == "capture":
        shots = capture(args.out, args.pose or list(POSES), args.delay, args.reference)
        if not args.analyse:
            return 0 if shots else 1
        images = shots
    else:
        images = args.images

    results = [analyse(path) for path in images]
    for r in results:
        print(json.dumps(r))
    scored = [r["dE"] for r in results if "dE" in r]
    if scored:
        print(f"mean handover dE76 over {len(scored)} pose(s): {np.mean(scored):.2f}")
    for key in ("ref_dE", "band_dE"):
        values = [r[key] for r in results if key in r]
        if values:
            print(f"mean {key} vs the all-instanced reference over {len(values)} pose(s): "
                  f"{np.mean(values):.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
