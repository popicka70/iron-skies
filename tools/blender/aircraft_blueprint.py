"""Blueprint-driven outlines for the aircraft builders.

`tools/blueprint_extract.py` digitises a CC0/public-domain 3-view drawing into
`art/aircraft/<id>/profiles.json`. This module maps those outlines into the
Blender model frame (+Y nose, +Z up, metres, origin at the sim CoG) and answers the
questions a builder asks while lofting:

* fuselage top/bottom/half-width at a station, with *windows* where the drawing's
  silhouette is something else (canopy, wing, radiators, tailplane, fin) bridged by
  a smooth monotone curve;
* wing/tailplane leading and trailing edges per span station;
* fin/rudder leading and trailing edges per height.

The model frame is fixed by two numbers per aircraft: the Y of the spinner tip
(`nose_y`) and the Z of the thrust line (`thrust_z`). Everything else comes from
the drawing, so the shape can be checked with `tools/blueprint_score.py`.
"""

from __future__ import annotations

import bisect
import json
import math
import os
from typing import Sequence

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _pchip(xs: Sequence[float], ys: Sequence[float], x: float) -> float:
    """Monotone cubic (Fritsch-Carlson) interpolation; clamps outside the range."""
    n = len(xs)
    if n == 0:
        raise ValueError("no samples")
    if n == 1 or x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    i = max(0, min(n - 2, bisect.bisect_right(xs, x) - 1))
    h = [xs[k + 1] - xs[k] for k in range(n - 1)]
    d = [(ys[k + 1] - ys[k]) / h[k] if h[k] else 0.0 for k in range(n - 1)]

    def slope(k: int) -> float:
        if k == 0:
            return d[0]
        if k == n - 1:
            return d[-1]
        if d[k - 1] * d[k] <= 0.0:
            return 0.0
        w1 = 2.0 * h[k] + h[k - 1]
        w2 = h[k] + 2.0 * h[k - 1]
        return (w1 + w2) / (w1 / d[k - 1] + w2 / d[k])

    t = (x - xs[i]) / h[i]
    m0 = slope(i) * h[i]
    m1 = slope(i + 1) * h[i]
    t2 = t * t
    t3 = t2 * t
    return ((2 * t3 - 3 * t2 + 1) * ys[i] + (t3 - 2 * t2 + t) * m0
            + (-2 * t3 + 3 * t2) * ys[i + 1] + (t3 - t2) * m1)


class Curve:
    """A sampled y->value curve with windows replaced by a smooth bridge."""

    def __init__(self, samples: Sequence[tuple[float, float]],
                 windows: Sequence[tuple[float, float]] = (),
                 anchors: Sequence[tuple[float, float]] = ()):
        kept = [(y, v) for y, v in samples
                if not any(min(a, b) <= y <= max(a, b) for a, b in windows)]
        kept.extend(anchors)
        kept.sort()
        merged: list[tuple[float, float]] = []
        for y, v in kept:
            if merged and abs(merged[-1][0] - y) < 1e-6:
                merged[-1] = (y, v)
            else:
                merged.append((y, v))
        self.ys = [y for y, _ in merged]
        self.vs = [v for _, v in merged]

    def __call__(self, y: float) -> float:
        return _pchip(self.ys, self.vs, y)


def smooth(samples: list[tuple[float, float]], radius: int = 1) -> list[tuple[float, float]]:
    """Box-filter the values to take the pixel staircase out of the outlines."""
    if radius <= 0:
        return samples
    out = []
    for i, (y, _) in enumerate(samples):
        lo = max(0, i - radius)
        hi = min(len(samples), i + radius + 1)
        out.append((y, sum(v for _, v in samples[lo:hi]) / (hi - lo)))
    return out


class Blueprint:
    """Drawing outlines in the model frame for one aircraft."""

    def __init__(self, aircraft: str, nose_y: float, thrust_z: float):
        path = os.path.join(ROOT, "art", "aircraft", aircraft, "profiles.json")
        with open(path, encoding="utf-8") as handle:
            self.data = json.load(handle)
        self.nose_y = nose_y
        columns = self.data["side"]["columns"]
        # Drawing Z of the thrust line: centre of the spinner tip column.
        z0 = 0.5 * (columns[0]["top"] + columns[0]["bottom"])
        self.dz = thrust_z - z0

    # -- frame -------------------------------------------------------------
    def y(self, s: float) -> float:
        return self.nose_y - s

    def s(self, y: float) -> float:
        return self.nose_y - y

    # -- raw outlines (model frame, sorted by y) ---------------------------
    def side_top_samples(self) -> list[tuple[float, float]]:
        return sorted((self.y(c["s"]), c["top"] + self.dz)
                      for c in self.data["side"]["columns"])

    def side_bottom_samples(self) -> list[tuple[float, float]]:
        return sorted((self.y(c["s"]), c["bottom"] + self.dz)
                      for c in self.data["side"]["columns"])

    def plan_half_width_samples(self, max_half: float = 10.0) -> list[tuple[float, float]]:
        """Half width of the run that contains the centre line, per station."""
        out = []
        for c in self.data["top"]["stations"]:
            for a, b in c["runs"]:
                if b <= 0.0 <= a:
                    out.append((self.y(c["s"]), min(max_half, 0.5 * (a - b))))
                    break
        return sorted(out)

    def top_curve(self, windows=(), anchors=(), radius=1) -> Curve:
        return Curve(smooth(self.side_top_samples(), radius), windows, anchors)

    def bottom_curve(self, windows=(), anchors=(), radius=1) -> Curve:
        return Curve(smooth(self.side_bottom_samples(), radius), windows, anchors)

    def half_width_curve(self, windows=(), anchors=(), radius=1) -> Curve:
        return Curve(smooth(self.plan_half_width_samples(), radius), windows, anchors)

    # -- lifting surfaces ---------------------------------------------------
    def planform(self, y_min: float, y_max: float, x_min: float = 0.0,
                 radius: int = 1) -> list[tuple[float, float, float]]:
        """(|x|, leading-edge y, trailing-edge y) for the run inside [y_min, y_max].

        Both halves are averaged so the surface is symmetric; stations are
        ordered from the root outwards.
        """
        per_x: dict[float, list[tuple[float, float]]] = {}
        for row in self.data["top"]["spanwise"]:
            x = abs(row["x"])
            if x < x_min:
                continue
            best = None
            for s_le, s_te in row["runs"]:
                le, te = self.y(s_le), self.y(s_te)
                if te >= y_min - 0.05 and le <= y_max + 0.05:
                    if best is None or (le - te) > (best[0] - best[1]):
                        best = (le, te)
            if best is not None:
                per_x.setdefault(round(x, 2), []).append(best)
        stations = []
        for x in sorted(per_x):
            values = per_x[x]
            stations.append((x, sum(v[0] for v in values) / len(values),
                             sum(v[1] for v in values) / len(values)))
        if radius and len(stations) > 2:
            le = smooth([(x, a) for x, a, _ in stations], radius)
            te = smooth([(x, b) for x, _, b in stations], radius)
            stations = [(x, le[i][1], te[i][1]) for i, (x, _, _) in enumerate(stations)]
        return stations

    def fin_outline(self, y_min: float, y_max: float, z_min: float,
                    radius: int = 1) -> list[tuple[float, float, float]]:
        """(z, leading-edge y, trailing-edge y) of the side-view run in [y_min, y_max]."""
        out = []
        for row in self.data["side"]["rows"]:
            z = row["z"] + self.dz
            if z < z_min:
                continue
            for s_le, s_te in row["runs"]:
                le, te = self.y(s_le), self.y(s_te)
                if te >= y_min - 0.05 and le <= y_max + 0.05 and le - te > 0.02:
                    out.append((z, le, te))
                    break
        out.sort()
        if radius and len(out) > 2:
            le = smooth([(z, a) for z, a, _ in out], radius)
            te = smooth([(z, b) for z, _, b in out], radius)
            out = [(z, le[i][1], te[i][1]) for i, (z, _, _) in enumerate(out)]
        return out


class Planform:
    """Leading/trailing edge lookup by |x| with a closed, rounded tip."""

    def __init__(self, stations: list[tuple[float, float, float]], root_x: float,
                 tip_x: float):
        inner = [s for s in stations if s[0] >= root_x]
        if not inner:
            raise ValueError("planform has no stations outboard of the root")
        # Extend the root station inwards to the centre line.
        self.xs = [0.0] + [s[0] for s in inner]
        self.le = [inner[0][1]] + [s[1] for s in inner]
        self.te = [inner[0][2]] + [s[2] for s in inner]
        self.tip_x = tip_x

    def edges(self, x: float) -> tuple[float, float]:
        a = min(abs(x), self.tip_x)
        return _pchip(self.xs, self.le, a), _pchip(self.xs, self.te, a)

    def chord(self, x: float) -> float:
        le, te = self.edges(x)
        return max(le - te, 1e-4)


def span_stations(tip_x: float, count: int, root_x: float = 0.0) -> list[float]:
    """Spanwise stations, denser towards the tip (cosine spacing) so the tip closes."""
    out = []
    for i in range(count):
        t = i / (count - 1)
        out.append(root_x + (tip_x - root_x) * math.sin(0.5 * math.pi * t))
    return out


def egg_section(y: float, half_width: float, z_top: float, z_bottom: float,
                count: int = 32, breadth_frac: float = 0.5, n_upper: float = 2.2,
                n_lower: float = 2.4, x_offset: float = 0.0) -> list[tuple[float, float, float]]:
    """Closed fuselage ring: two superellipse halves meeting at the max-breadth line.

    `breadth_frac` is the height of the maximum breadth above the bottom as a
    fraction of the depth; the upper and lower halves can be rounder or boxier.
    Starts at the starboard breadth line and runs counter-clockwise seen from the
    nose, matching :func:`aircraft_common.superellipse`.
    """
    z_mid = z_bottom + breadth_frac * (z_top - z_bottom)
    upper = z_top - z_mid
    lower = z_mid - z_bottom
    points = []
    for i in range(count):
        angle = 2.0 * math.pi * i / count
        c = math.cos(angle)
        s = math.sin(angle)
        n = n_upper if s >= 0.0 else n_lower
        p = 2.0 / n
        x = half_width * math.copysign(abs(c) ** p, c)
        z = z_mid + (upper if s >= 0.0 else lower) * math.copysign(abs(s) ** p, s)
        points.append((x + x_offset, y, z))
    return points
