#!/usr/bin/env python3
"""Do gunners shoot their own aircraft? Casts the bore line over each mount's arc (spec 0119).

``check_station_arcs.py`` asks what the gunner sees; this asks where the rounds go. A mount may point at
its own wing, but then an ``occlusion`` cone in ``gunners.json`` must stop the trigger there. Judged with
flaps, control surfaces and gear as modelled (flaps up). Mounts in ``LIMITS`` fail above their limit.

    python3 tools/check_gun_arcs.py [--aircraft he111-h16 ...] [--verbose]
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_crew_stations as crew  # noqa: E402
from check_station_arcs import AIRCRAFT, aim_rotation  # noqa: E402

# Greatest share of the free aims that may end in the own airframe.
LIMITS = {
    ("he111-h16", "waist_l"): 0.0,
    ("he111-h16", "waist_r"): 0.0,
    ("b25j", "waist_l"): 0.0,
    ("b25j", "waist_r"): 0.0,
    ("b24j", "ball"): 0.0,
}
STEP_DEG = 5.0
RANGE_M = 40.0
OWN_NODES = ("ExteriorHideCap_", "ExteriorTurretYaw_", "ExteriorTurretPitch_", "GunnerHead_")


def aims(mount: dict, step: float = STEP_DEG) -> list[tuple[float, float]]:
    az0, az1 = mount["azimuth"]
    el0, el1 = mount["elevation"]
    if az1 < az0:
        az1 += 360.0
    return [(az, el) for az in np.linspace(az0, az1, round((az1 - az0) / step) + 1)
            for el in np.linspace(el0, el1, round((el1 - el0) / step) + 1)]


def is_free(mount: dict, az: float, el: float) -> bool:
    return crew.find_occluding_cone(crew.az_el_to_body_dir(az, el), mount.get("occlusion") or []) is None


def own_part_hit(exterior: crew.GlbScene, mount: dict, az: float, el: float) -> str | None:
    """The exterior part that a round fired at this aim meets, from the muzzle on."""
    hidden: set[int] = set()
    for prefix in OWN_NODES:
        for n in exterior.name_to_indices.get(prefix + mount["name"], []):
            hidden |= exterior.subtree_nodes(n)
    x, y, z = mount["pivot"]
    direction = aim_rotation(az, el) @ np.array([0.0, 0.0, -1.0])
    origin = np.array([y, -z, -x]) + direction * mount["barrelLengthM"]
    best, name = RANGE_M, None
    for c in exterior.opaque_chunks:
        if c.node_idx in hidden:
            continue
        t = crew.raycast_triangles_closest(origin, direction, c.tris, 0.02, best)
        if t is not None:
            best, name = t, c.node_name
    return name


def check(aircraft: str) -> list[tuple[str, str, int, Counter]]:
    folder = AIRCRAFT / aircraft
    exterior = crew.load_glb_scene(folder / "model" / f"{aircraft}_lod0.glb")
    rows = []
    for mount in json.loads((folder / "gunners.json").read_text(encoding="utf-8"))["mounts"]:
        free = [a for a in aims(mount) if is_free(mount, *a)]
        rows.append((aircraft, mount["name"], len(free),
                     Counter(n for a in free if (n := own_part_hit(exterior, mount, *a)))))
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--aircraft", nargs="*", help="default: every aircraft with gunners.json")
    ap.add_argument("--verbose", action="store_true", help="also name the parts that are hit")
    args = ap.parse_args()
    ids = args.aircraft or sorted(p.parent.name for p in AIRCRAFT.glob("*/gunners.json"))
    failed = False
    with ProcessPoolExecutor(max_workers=6) as pool:
        for rows in pool.map(check, ids):
            for aircraft, sid, tested, hits in rows:
                limit = LIMITS.get((aircraft, sid))
                share = sum(hits.values()) / tested if tested else 1.0
                bad = limit is not None and share > limit
                failed |= bad
                why = "  " + ", ".join(f"{n} {k}" for n, k in hits.most_common(4)) if args.verbose or bad else ""
                print(f"{'FAIL' if bad else 'ok  ' if limit is not None else 'info'} {aircraft} {sid}: "
                      f"{sum(hits.values())} of {tested} free aims hit the own airframe ({share:.0%}){why}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
