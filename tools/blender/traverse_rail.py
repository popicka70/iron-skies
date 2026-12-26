"""The azimuth rail of an open dorsal gunner station (spec 0119)."""
from __future__ import annotations

import math

OPEN_HALF_DEG = 95.0


def traverse_rail(mb, z: float, radius: float, bar: float, mat: str, *, segs: int) -> None:
    """Add the gun side of the rail to the MeshBuilder ``mb``; the gunner's side (+Y) stays open.

    The eye swings with the gun and sinks below the rail once the gun rises about 40 deg, so a closed
    ring crosses the sight a hand's width before the eye.
    """
    span = 360.0 - 2.0 * OPEN_HALF_DEG
    steps = 14
    pts = []
    for i in range(steps + 1):
        a = math.radians(OPEN_HALF_DEG + span * i / steps)
        pts.append((radius * math.sin(a), radius * math.cos(a), z))
    mb.tube(pts, bar, mat, segs=segs)
