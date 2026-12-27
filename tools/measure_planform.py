#!/usr/bin/env python3
"""Measure wing and tailplane of a shipped LOD0 from straight above, without Blender.

A picture hides a wrong chord or sweep, and span and length can be right while the wing is not
(spec 0120). This draws the outline from above (propellers, guns, gear and aerials left out), reads
leading and trailing edge at fixed span stations and works out the gross wing area, with the part
inside fuselage and nacelles carried over from the wing on both sides of them.

    python3 tools/measure_planform.py --aircraft tu2 wellington-bx [--json out.json] [--png dir]

``area`` is compared with ``wingAreaM2`` of ``aircraft.json``. ``ripple`` is the largest distance of an
edge from its own 1.2 m moving average outboard of the nacelles: a real wing edge is straight or a slow
curve, so more than about 2 cm is a wave in the loft. ``--png`` writes the outline at 40 px/m for an
overlay on a drawing. Runs one process per aircraft. A biplane shows both wings as one outline, so its area
cannot be compared.
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from check_airframe_skin import load  # noqa: E402

SCALE = 40
SKIP = ("Needle", "Cockpit", "Fallback", "Prop", "Gear", "Gun", "gun_metal", "Aerial", "Antenna", "Wire")
GAP = 0.15
STEP = 0.025
GRID = np.arange(STEP / 2, 25.0, STEP)
STATIONS = (0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95)


def outline(tri: np.ndarray, a: int, b: int, scale: float = SCALE) -> tuple[np.ndarray, np.ndarray]:
    """Filled silhouette on axes ``a`` (columns) and ``b`` (rows), and the coordinate of pixel (0, 0)."""
    p = tri[:, :, (a, b)]
    lo = p.min((0, 1)) - 0.1
    size = np.ceil((p.max((0, 1)) + 0.1 - lo) * scale).astype(int)
    image = Image.new("1", tuple(size.tolist()))
    pen = ImageDraw.Draw(image)
    for t in ((p - lo) * scale).reshape(len(p), 6):
        pen.polygon(t.tolist(), fill=1)
    return np.asarray(image), lo


def find(node, key: str):
    """First value of ``key`` anywhere in a JSON tree."""
    if isinstance(node, dict):
        if key in node:
            return node[key]
        node = list(node.values())
    if isinstance(node, list):
        for child in node:
            value = find(child, key)
            if value is not None:
                return value
    return None


def edges(mask: np.ndarray, lo: np.ndarray, wing_z: float, xs: np.ndarray) -> np.ndarray:
    """Leading and trailing edge at each ``xs``; hinge gaps under ``GAP`` belong to the wing."""
    row = (wing_z - lo[1]) * SCALE
    out = np.full((len(xs), 2), np.nan)
    for i, x in enumerate(xs):
        found: list[list[int]] = []
        for p, q in runs(mask[:, min(int((x - lo[0]) * SCALE), mask.shape[1] - 1)]):
            if found and p - found[-1][1] < GAP * SCALE:
                found[-1][1] = q
            else:
                found.append([p, q])
        if found:
            p, q = min(found, key=lambda r: max(r[0] - row, row - r[1], 0))
            out[i] = p / SCALE + lo[1], q / SCALE + lo[1]
    return out


def bodies(x: np.ndarray, le: np.ndarray, te: np.ndarray, hubs: list[float]) -> np.ndarray:
    """Stations where the fuselage or a nacelle, not the wing, makes the outline."""
    covered = np.zeros(len(x), bool)
    for hub in [0.0, *hubs]:
        reach = 1.9
        beside = [(x > hub + s * reach - 0.2) & (x < hub + s * reach + 0.2) for s in (-1, 1)]
        beside = [m for m in beside if m.any()] or [x > 0]
        near = np.abs(x - hub) < reach
        for edge, sign in ((le, -1), (te, 1)):
            points = sorted((float(x[m].mean()), float(np.nanmedian(edge[m]))) for m in beside)
            line = np.interp(x, *zip(*points))
            covered |= near & (sign * (edge - line) > 0.12)
    pad = int(0.15 / STEP)
    return np.convolve(covered, np.ones(2 * pad + 1), "same") > 0


def inside(x: np.ndarray, edge: np.ndarray, clear: np.ndarray) -> np.ndarray:
    """Edge of the bare wing: straight across a nacelle, and on to the centre line in the fuselage."""
    out = np.interp(x, x[clear], edge[clear])
    first = x[clear][0]
    if first > 1.0:  # no wing between fuselage and nacelle to read: carry the taper on
        near = clear & (x < first + 2.0)
        fit = np.polyfit(x[near], edge[near], 1)
        out = np.where(x < first, np.polyval(fit, x), out)
    return out


def ripple(edge: np.ndarray) -> float:
    """Largest distance from the 1.2 m moving average (linear trend and pitot tubes taken out, ends left off)."""
    n = int(1.2 / STEP) | 1
    if len(edge) < 2 * n:
        return 0.0
    edge = np.median(np.lib.stride_tricks.sliding_window_view(np.pad(edge, 4, "edge"), 9), axis=1)
    t = np.arange(len(edge))
    flat = edge - np.polyval(np.polyfit(t, edge, 1), t)
    return float(np.abs(flat - np.convolve(flat, np.ones(n) / n, "same"))[n // 2:-(n // 2)].max())


def runs(column: np.ndarray) -> list[tuple[int, int]]:
    edges = np.flatnonzero(np.diff(np.concatenate(([0], column.astype(np.int8), [0]))))
    return [(int(p), int(q)) for p, q in edges.reshape(-1, 2)]


def measure(job: tuple[str, str | None, str | None]) -> dict:
    aircraft, glb, png = job
    path = Path(glb) if glb else ROOT / f"game/assets/aircraft/{aircraft}/model/{aircraft}_lod0.glb"
    tri, _, names = load(path, skip=SKIP)
    every, _, every_name = load(path, skip=())
    prop = every[np.array(["Prop" in n for n in every_name])]
    hubs = sorted({round(abs(float(t)) * 2) / 2 for t in prop[:, :, 0].mean(1) if abs(t) > 1.0}) if len(prop) else []
    # Game frame: +X starboard, -Z forward. Columns are the span, rows run nose to tail.
    mask, lo = outline(tri, 0, 2)
    half = float(np.abs(tri[:, :, 0]).max())
    aileron = tri[np.array(["Aileron" in n for n in names])]
    wing_z = float(aileron[:, :, 2].mean()) if len(aileron) else 0.0

    left, right = (edges(mask, lo, wing_z, sign * GRID[GRID < half]) for sign in (-1, 1))
    x = GRID[GRID < half]
    le, te = np.nanmean([left, right], axis=0).T
    if not hubs:  # jets: the point furthest ahead outside the fuselage
        out = x > 1.6
        hubs = [float(x[out][np.nanargmin(le[out])])] if np.nanmin(le[out]) < np.nanmedian(le[out]) - 0.8 else []
    clear = ~bodies(x, le, te, hubs)
    clear &= np.isfinite(le)
    le_wing, te_wing = (inside(x, e, clear) for e in (le, te))
    area = 2 * float(np.sum(te_wing - le_wing)) * STEP

    outer = x > (x[~clear].max() if (~clear).any() else 0) + 0.2
    outer &= x < 0.93 * half
    skew = np.abs(left - right)[clear]
    stations = [{"at": f, "x_m": round(f * half, 2),
                 **{k: round(float(np.interp(f * half, x, v)), 3)
                    for k, v in (("le_z", le_wing), ("te_z", te_wing), ("chord_m", te_wing - le_wing))}}
                for f in STATIONS]
    a, b = stations[3], stations[6]
    quarter = [s["le_z"] + s["chord_m"] / 4 for s in (a, b)]
    published = find(json.loads((ROOT / f"game/assets/aircraft/{aircraft}/aircraft.json").read_text()), "wingAreaM2")
    tail = np.argwhere(mask[int((float(np.nanmax(te[clear])) + 0.6 - lo[1]) * SCALE):])
    out = {"aircraft": aircraft, "span_m": round(2 * half, 2),
           "length_m": round(float(np.ptp(tri[:, :, 2])), 2),
           "area_m2": round(area, 1), "published_area_m2": published,
           "quarter_sweep_deg": round(float(np.degrees(np.arctan2(quarter[1] - quarter[0], b["x_m"] - a["x_m"]))), 1),
           "ripple_le_cm": round(100 * ripple(le[outer]), 1), "ripple_te_cm": round(100 * ripple(te[outer]), 1),
           "left_right_cm": round(100 * float(np.nanpercentile(skew, 98)), 1),
           "tailplane_span_m": round(float(np.ptp(tail[:, 1])) / SCALE, 2) if len(tail) else None,
           "stations": stations}
    if png:
        Path(png).mkdir(parents=True, exist_ok=True)
        for name, (a, b) in {"top": (0, 2), "side": (2, 1), "front": (0, 1)}.items():
            m, _ = outline(tri, a, b)
            m = m if name == "top" else m[::-1]
            Image.fromarray(np.where(m, 0, 255).astype(np.uint8)).save(Path(png) / f"{aircraft}-{name}.png")
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--aircraft", nargs="+", required=True)
    parser.add_argument("--glb", help="measure this file (one aircraft)")
    parser.add_argument("--json", type=Path)
    parser.add_argument("--png")
    args = parser.parse_args()
    jobs = [(a, args.glb, args.png) for a in args.aircraft]
    with ProcessPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(measure, jobs))
    for r in results:
        pub = r["published_area_m2"]
        print(f"{r['aircraft']:14s} span {r['span_m']:.2f} length {r['length_m']:.2f} area {r['area_m2']:.1f}" +
              (f" ({100 * (r['area_m2'] / pub - 1):+.1f}% of {pub:g})" if pub else "") +
              f" sweep {r['quarter_sweep_deg']:.1f} tail {r['tailplane_span_m']} ripple LE {r['ripple_le_cm']}"
              f" TE {r['ripple_te_cm']} L/R {r['left_right_cm']} cm  chords " +
              " ".join(f"{s['at']:.2f}:{s['chord_m']:.2f}" for s in r["stations"]))
    if args.json:
        args.json.write_text(json.dumps(results, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
