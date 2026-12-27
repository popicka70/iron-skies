#!/usr/bin/env python3
"""Find a notch or a step in the side outline of the fin tip, where the fin ends and the rudder begins.

Fin, hinge cove and rudder are made one after the other. When their tips do not end on one curve, the outline has a step or a slot at the
hinge that no drawing shows (La-7, 2026-12-27: the cove stood 4.5 cm in front of the leading edge). Here: how far the outline of LOD0 to
LOD2 lies below its own convex hull within ``REACH`` of the top of the hinge. A real tip bulges outwards there, whatever its shape.

    python3 tools/check_fin_tip.py [--aircraft la7 ...] [--glb file.glb]

Exit 1 when an aircraft with a ``[[tip]]`` in its ``gear.toml`` has more than ``LIMIT_MM``. The others are only listed ("look"): some real
rudders have a horn or a step there. Aircraft without a rudder in the middle (twin fins, no rudder) are skipped.
"""

from __future__ import annotations

import argparse
import sys
import tomllib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_airframe_skin import AIRCRAFT, load  # noqa: E402

LIMIT_MM = 5.0
RUDDERS = ("Rudder", "RudderSurface", "RudderBody")
SLIT = 10      # millimetres: a narrower gap is the hinge gap, not a notch
REACH = 0.12   # metres before and behind the top of the hinge
STEP = 0.001   # one sample a millimetre


def outline(tri: np.ndarray, z: np.ndarray) -> np.ndarray:
    """Greatest height of the triangles at each ``z``; NaN where there is none."""
    top = np.full(len(z), np.nan)
    a, b = tri[:, (0, 1, 2)].reshape(-1, 3), tri[:, (1, 2, 0)].reshape(-1, 3)
    for p, q in zip(a, b):
        if p[2] > q[2]:
            p, q = q, p
        i = np.arange(*np.searchsorted(z, (p[2], q[2]), side="left"))
        if len(i):
            top[i] = np.fmax(top[i], p[1] + (q[1] - p[1]) * (z[i] - p[2]) / (q[2] - p[2]))
    return top


def notch(tri: np.ndarray, names: np.ndarray) -> tuple[float, float] | None:
    """Depth of the deepest notch in mm and its z, or None without a rudder in the middle."""
    rudder = tri[np.isin(names, RUDDERS)]
    if not len(rudder) or abs(rudder[:, :, 0].mean()) > 0.2:
        return None
    high = rudder[:, :, 1].max()
    hinge = rudder[rudder[:, :, 1] > high - 0.05][:, 2].min()
    z = hinge + np.arange(-REACH - SLIT * STEP, REACH + SLIT * STEP, STEP)
    near = tri[(np.abs(tri[:, :, 0]).max(1) < 0.25) & (tri[:, :, 1].max(1) > high - 0.4)
               & (tri[:, :, 2].max(1) > z[0]) & (tri[:, :, 2].min(1) < z[-1])]
    top = outline(near, z)
    top = np.nan_to_num(top, nan=0.0)
    for pick in (np.max, np.min):  # narrow gaps are closed, all else stays; the extra samples at both ends are used up
        top = pick(np.lib.stride_tricks.sliding_window_view(top, SLIT + 1), axis=1)
    z = z[SLIT:-SLIT]
    hull: list[int] = []
    for i in range(len(z)):
        while len(hull) > 1 and (top[i] - top[hull[-2]]) * (z[hull[-1]] - z[hull[-2]]) >= (top[hull[-1]] - top[hull[-2]]) * (z[i] - z[hull[-2]]):
            hull.pop()
        hull.append(i)
    depth = np.interp(z, z[hull], top[hull]) - top
    return float(depth.max() * 1000), float(z[depth.argmax()])


def measure(path: Path) -> tuple[str, tuple[float, float] | None]:
    tri, culled, names = load(path)
    skin = culled | np.isin(names, RUDDERS) if culled.any() else np.full(len(tri), True)  # LOD1 and LOD2 have one material
    return path.stem, notch(tri[skin], names[skin])


def has_tip(aircraft: str) -> bool:
    spec = AIRCRAFT.parents[2] / "art/aircraft" / aircraft / "gear.toml"
    return spec.exists() and "tip" in tomllib.loads(spec.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--aircraft", nargs="*")
    parser.add_argument("--glb", type=Path)
    args = parser.parse_args()
    paths = [args.glb] if args.glb else [p for d in sorted(AIRCRAFT.iterdir()) if not args.aircraft or d.name in args.aircraft
                                         for p in sorted((d / "model").glob(f"{d.name}_lod[012].glb"))]
    bad = 0
    with ProcessPoolExecutor(8) as pool:
        for name, found in pool.map(measure, paths):
            if found is None:
                print(f"--   {name}: no rudder in the middle")
                continue
            high = found[0] > LIMIT_MM
            wrong = high and has_tip(name.rsplit("_", 1)[0])
            bad += wrong
            print(f"{'BAD ' if wrong else 'look' if high else 'ok  '} {name}: {found[0]:5.1f} mm at z {found[1]:.3f}")
    return 1 if bad or not paths else 0


if __name__ == "__main__":
    sys.exit(main())
