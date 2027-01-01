#!/usr/bin/env python3
"""Compare the side outline of a shipped LOD0 with measured points of the real aircraft.

``blueprint_score.py`` gives one overlap for the whole view, and a fin that is 30 cm too tall costs only 2 % of it.
This looks at every point by itself: ``art/aircraft/<id>/side_profile.toml`` holds the outline (``top``, ``bottom``),
steep edges (``[[edge]]``), heights of single parts (``[[level]]``), half widths from a top view (``[[width]]``) and the place
of parts that stand out of the outline, such as wheels, exhausts and masts (``[[part]]``), in the frame of the model. A
point of ``top`` or ``bottom`` may carry its own tolerance as a third number.

    python3 tools/check_side_profile.py [--aircraft p51d-25] [--glb file.glb] [--json out.json]

Without ``--aircraft`` it checks every aircraft that has the file. Exit 1 when a point is off by more than its tolerance.
``--json`` writes ``{"<aircraft>": [{"name", "wanted", "found", "error", "ok"}, ...]}`` (each aircraft maps to a list of rows).
"""

from __future__ import annotations

import argparse
import json
import sys
import tomllib
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from check_airframe_skin import load  # noqa: E402

STEP = 0.005  # metres between samples along the fuselage
SKIP = ("Needle", "Cockpit", "Fallback", "CanopyFrameLegacy")
APART = ("Propeller", "Prop", "Gear", "Hardware", "Optional", "Sight")  # not in the outline; ``[[part]]`` can look at them


def silhouette(tri: np.ndarray, across: bool = False) -> np.ndarray:
    """Points on every triangle edge, seen from the side: columns y (forward) and z (up), or x (sideways) with ``across``."""
    p = np.stack([-tri[:, :, 2], tri[:, :, 0 if across else 1]], -1)
    out = [p.reshape(-1, 2)]
    for i, j in ((0, 1), (1, 2), (2, 0)):
        a, b = p[:, i], p[:, j]
        n = np.ceil(np.abs(a - b).max(1) / STEP).astype(int)
        k = np.repeat(np.arange(len(a)), n)
        start = np.repeat(np.cumsum(n) - n, n)
        f = ((np.arange(len(k)) - start) / np.repeat(np.maximum(n, 1), n))[:, None]
        out.append(a[k] + (b[k] - a[k]) * f)
    return np.concatenate(out)


def extreme(values: np.ndarray, high: bool) -> float:
    if not len(values):
        return float("nan")
    return float(values.max() if high else values.min())


def measure(tri: np.ndarray, names: np.ndarray, spec: dict) -> list[dict]:
    """One row per reference point: name, wanted, found, error in metres and whether it is inside the tolerance."""
    default = spec["tolerance_m"]
    apart = {n: any(s in n for s in APART) for n in set(names)}
    whole = silhouette(tri[np.array([not apart[n] for n in names], bool)])
    rows = []

    def add(name: str, wanted: float, found: float, tolerance: float) -> None:
        error = found - wanted
        rows.append({"name": name, "wanted": wanted, "found": round(found, 4), "error": round(error, 4),
                     "ok": bool(abs(error) <= tolerance)})  # NaN is not ok

    for side in ("top", "bottom"):
        for y, z, *tolerance in spec.get(side, ()):
            near = whole[np.abs(whole[:, 0] - y) < STEP]
            add(f"{side} y {y:+.2f}", z, extreme(near[:, 1], side == "top"), *(tolerance or [default]))
    for e in spec.get("edge", ()):
        p = silhouette(tri[np.isin(names, e["node"])])
        p = p[(np.abs(p[:, 1] - e["z"]) < STEP) & (p[:, 0] < e.get("aft_of", np.inf))]
        add(e["name"], e["y"], extreme(p[:, 0], e["edge"] == "front"), e.get("tolerance_m", default))
    for e in spec.get("level", ()):
        p = silhouette(tri[np.isin(names, e["node"])])
        p = p[(p[:, 0] >= e["window"][0]) & (p[:, 0] <= e["window"][1])][:, 1]
        found = (extreme(p, True) + extreme(p, False)) / 2 if e["side"] == "middle" else extreme(p, e["side"] == "high")
        add(e["name"], e["z"], found, e.get("tolerance_m", default))
    for e in spec.get("width", ()):
        p = silhouette(tri[np.isin(names, e["node"])], across=True)
        p = np.abs(p[np.abs(p[:, 0] - e["y"]) < 2 * STEP][:, 1])
        add(e["name"], e["x"], extreme(p, True), e.get("tolerance_m", default))
    for e in spec.get("part", ()):
        p = silhouette(tri[np.isin(names, e["node"])])
        (y0, y1), (z0, z1) = e.get("y", (-np.inf, np.inf)), e.get("z", (-np.inf, np.inf))
        p = p[(p[:, 0] >= y0) & (p[:, 0] <= y1) & (p[:, 1] >= z0) & (p[:, 1] <= z1)]
        for axis, key in enumerate(("at_y", "at_z")):
            for side, wanted in e.get(key, {}).items():
                ends = extreme(p[:, axis], True), extreme(p[:, axis], False)
                found = {"high": ends[0], "front": ends[0], "low": ends[1], "rear": ends[1], "middle": sum(ends) / 2}[side]
                add(f"{e['name']}, {side} {key[3:]}", wanted, found, e.get("tolerance_m", default))
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--aircraft", nargs="+")
    parser.add_argument("--glb", type=Path, help="measure this file (one aircraft)")
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    ids = args.aircraft or sorted(p.parent.name for p in (ROOT / "art/aircraft").glob("*/side_profile.toml"))
    report, bad = {}, 0
    for aircraft in ids:
        spec = tomllib.loads((ROOT / "art/aircraft" / aircraft / "side_profile.toml").read_text())
        glb = args.glb or ROOT / f"game/assets/aircraft/{aircraft}/model/{aircraft}_lod0.glb"
        tri, _, names = load(glb, skip=SKIP)
        rows = report[aircraft] = measure(tri, np.array(names), spec)
        off = [r for r in rows if not r["ok"]]
        bad += len(off)
        for r in off:
            print(f"  {aircraft} {r['name']}: {r['found']:.3f}, wanted {r['wanted']:.3f} ({r['error'] * 100:+.1f} cm)")
        total = sum(abs(r["error"]) for r in rows)
        print(f"{aircraft}: {len(off)} of {len(rows)} points off, {total * 1000:.0f} mm in total")
    if args.json:
        args.json.write_text(json.dumps(report, indent=1) + "\n")
    print("SIDE PROFILE OK" if not bad else f"SIDE PROFILE FAILED: {bad} points")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
