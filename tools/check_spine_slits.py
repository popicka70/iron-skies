#!/usr/bin/env python3
"""Find slits in the hull behind the pilot: sky or ground where the skin should be closed.

A sheet of skin that ends above the skin below it leaves a gap that no outside view shows, but the pilot who looks back looks
between the two sheets and out at the end (La-7, 2026-12-27: 2 to 13 mm high, 3.4 square degrees). The hull liner cannot close it.

LOD0 and cockpit are drawn from the pilot's eye (upright, leaning, low) towards the tail, without glass. A sight line is a slit when it meets nothing,
although it ran inside the hull: with ``Fuselage*`` skin above and below it. Aircraft without such parts (one ``ExteriorStatic``
with wing and tail, mostly bombers with windows behind the pilot) are skipped.

    python3 tools/check_spine_slits.py [--aircraft la7 ...] [--glb lod0.glb]

Exit 1 when an aircraft has more than ``LIMIT_DEG2``.
"""

from __future__ import annotations

import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_airframe_skin import AIRCRAFT, load  # noqa: E402
from measure_windscreen_geometry import EYES, NON_ARMORED_EYES  # noqa: E402

ALL_EYES = {**EYES, **NON_ARMORED_EYES}
LIMIT_DEG2 = 0.3
# Not drawn in the pilot's view.
SKIP = ("Legacy", "Pilot", "Crew", "Fallback", "Propeller")
YAW, PITCH = 25.0, (-25.0, 6.0)  # degrees from straight back
PX_PER_DEG = 12.0
NEAR, FAR = 0.05, 6.0            # metres
MAP = 200                        # pixels per metre of the hull seen from above
CLEAR = 0.004                    # a sight line runs inside the hull when the skin is this far above and below it
STEP = 0.02
HEADS = ((0.0, 0.0, 0.0), (0.12, 0.05, 0.0), (-0.12, 0.05, 0.0), (0.0, -0.05, 0.0))  # upright, leaning to each side, sunk down
MIN_STEPS = 3                    # ... for this many steps


def clip_near(tri: np.ndarray, near: float) -> np.ndarray:
    """The part of every triangle behind the plane z = ``near`` (z points to the tail)."""
    d = tri[:, :, 2] - near
    count = (d > 0).sum(1)
    out = [tri[count == 3]]
    cut = (count > 0) & (count < 3)
    for t, h in zip(tri[cut], d[cut]):
        ring = []
        for i in range(3):
            j = (i + 1) % 3
            if h[i] > 0:
                ring.append(t[i])
            if h[i] * h[j] < 0:
                ring.append(t[i] + (t[j] - t[i]) * h[i] / (h[i] - h[j]))
        out += [np.array([[ring[0], ring[k], ring[k + 1]]]) for k in range(1, len(ring) - 1)]
    return np.concatenate(out)


def highest(px: np.ndarray, value: np.ndarray, height: int, width: int) -> np.ndarray:
    """Largest ``value`` of all triangles per pixel, -inf where there is none."""
    out = np.full((height, width), -np.inf)
    lo = np.maximum(np.floor(px.min(1)).astype(int), 0)
    hi = np.minimum(np.ceil(px.max(1)).astype(int), (width - 1, height - 1))
    for i in np.flatnonzero((lo <= hi).all(1)):
        a, b, c = px[i]
        d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(d) < 1e-9:
            continue
        x = np.arange(lo[i, 0], hi[i, 0] + 1)[None, :]
        y = np.arange(lo[i, 1], hi[i, 1] + 1)[:, None]
        u = ((b[1] - c[1]) * (x - c[0]) + (c[0] - b[0]) * (y - c[1])) / d
        v = ((c[1] - a[1]) * (x - c[0]) + (a[0] - c[0]) * (y - c[1])) / d
        inside = (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9)
        part = out[lo[i, 1]:hi[i, 1] + 1, lo[i, 0]:hi[i, 0] + 1]
        np.maximum(part, np.where(inside, u * value[i, 0] + v * value[i, 1] + (1 - u - v) * value[i, 2], -np.inf), out=part)
    return out


def slits(skin: np.ndarray, everything: np.ndarray, eye: tuple[float, float, float]) -> tuple[float, str]:
    """Square degrees of the slits and where they are; ``skin``: hull triangles, ``everything``: all that hides the view."""
    centre = np.array(eye)
    k = PX_PER_DEG * 180.0 / np.pi  # pixels per unit of tan
    low, high = np.tan(np.radians(PITCH))
    width, height = int(2 * np.tan(np.radians(YAW)) * k), int((high - low) * k)
    t = clip_near(everything - centre, NEAR)
    px = np.stack([t[:, :, 0] / t[:, :, 2] * k + width / 2, (t[:, :, 1] / t[:, :, 2] - low) * k], -1)
    row, col = np.nonzero(np.isinf(highest(px, 1 / t[:, :, 2], height, width)))
    right, up = (col - width / 2) / k, row / k + low

    hull = skin - centre
    plan = np.stack([(hull[:, :, 0] + 1) * MAP, hull[:, :, 2] * MAP], -1)
    top = highest(plan, hull[:, :, 1], int(FAR * MAP), 2 * MAP)
    bottom = -highest(plan, -hull[:, :, 1], int(FAR * MAP), 2 * MAP)
    steps = np.zeros(len(row), int)
    for z in np.arange(0.3, FAR - STEP, STEP):
        x = np.rint((right * z + 1) * MAP).astype(int)
        ok = (x >= 0) & (x < 2 * MAP)
        line = int(z * MAP)
        y = up[ok] * z
        steps[ok] += (top[line, x[ok]] > y + CLEAR) & (bottom[line, x[ok]] < y - CLEAR)
    found = steps >= MIN_STEPS
    if not found.any():
        return 0.0, ""
    yaw, pitch = np.degrees(np.arctan(right[found])), np.degrees(np.arctan(up[found]))
    return found.sum() / PX_PER_DEG ** 2, f"{yaw.min():+.0f}..{yaw.max():+.0f} deg from straight back, {pitch.min():.1f}..{pitch.max():.1f} deg up"


def scan(job: tuple[str, str]) -> tuple[float, str] | None:
    aircraft, glb = job
    outside, _, names = load(Path(glb), skip=(), skip_tree=SKIP, glass=False)
    hull = np.array([n.startswith("Fuselage") for n in names])
    if not hull.any():
        return None
    cockpit = AIRCRAFT / aircraft / "model" / f"{aircraft}_cockpit.glb"
    parts = [outside] + ([load(cockpit, skip=(), skip_tree=SKIP, glass=False)[0]] if cockpit.exists() else [])
    everything = np.concatenate(parts)
    return max(slits(outside[hull], everything, tuple(np.add(ALL_EYES[aircraft], h))) for h in HEADS)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--aircraft", nargs="*", default=sorted(ALL_EYES))
    ap.add_argument("--glb", type=Path, help="this LOD0 instead of the shipped one (with one --aircraft)")
    args = ap.parse_args()
    files = [(a, str(args.glb or AIRCRAFT / a / "model" / f"{a}_lod0.glb")) for a in args.aircraft]
    with ProcessPoolExecutor(8) as pool:
        results = list(pool.map(scan, files))
    for (name, _), result in zip(files, results):
        if result is None:
            print(f"skip {name}: no Fuselage* part")
        else:
            print(f"{'FAIL' if result[0] > LIMIT_DEG2 else 'ok  '} {name}: {result[0]:.2f} deg2  {result[1]}".rstrip())
    return 1 if any(r and r[0] > LIMIT_DEG2 for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
