#!/usr/bin/env python3
"""Do gunners shoot their own aircraft? Casts the line of every barrel over each mount's arc (spec 0119).

``check_station_arcs.py`` asks what the gunner sees; this asks where the rounds go. A mount may point at
its own wing, but then an ``occlusion`` cone in ``gunners.json`` must stop the trigger there. Judged with
flaps and control surfaces as modelled (flaps up) and a retractable gear up. Any hit fails.

    python3 tools/check_gun_arcs.py [--aircraft he111-h16 ...] [--verbose]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_crew_stations as crew  # noqa: E402
from check_station_arcs import AIRCRAFT, aim_rotation  # noqa: E402

STEP_DEG = 5.0
RANGE_M = 40.0
# Aerial wires, window bars and other parts thinner than this are not worth a stopped trigger.
MIN_WIDTH_M = 0.025
GEAR = re.compile(r"^Gear|TailWheel")
BLADE = re.compile(r"Prop\w*Blade")
HUB = re.compile(r"Prop\w*Hub|Spinner")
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


class Airframe:
    """What a round from one mount can meet: the own exterior, with each propeller as the disc it sweeps."""

    def __init__(self, exterior: crew.GlbScene, mount: dict, fixed_gear: bool = False) -> None:
        self.mount = mount
        hidden: set[int] = set()
        for prefix in OWN_NODES:
            for n in exterior.name_to_indices.get(prefix + mount["name"], []):
                hidden |= exterior.subtree_nodes(n)
        chunks = [c for c in exterior.opaque_chunks if c.node_idx not in hidden
                  and (fixed_gear or not GEAR.search(c.node_name))]
        blades = [c for c in chunks if BLADE.search(c.node_name)]
        hubs = [_middle(c.tris) for c in chunks if HUB.search(c.node_name)]
        # (name, triangles, middle, radius) and (name, middle, radius)
        self.parts = []
        for c in chunks:
            if not (hubs and BLADE.search(c.node_name)):
                mid = _middle(c.tris)
                self.parts.append((c.node_name, c.tris, mid, _reach(c.tris - mid)))
        self.discs = []
        for c in blades if hubs else []:
            hub = min(hubs, key=lambda h: float(np.linalg.norm(h[:2] - _middle(c.tris)[:2])))
            mid = np.array([hub[0], hub[1], _middle(c.tris)[2]])
            self.discs.append((c.node_name, mid, _reach((c.tris - mid) * [1.0, 1.0, 0.0])))

    def hit(self, az: float, el: float) -> str | None:
        """The part that a round of any barrel meets at this aim, from the muzzle on."""
        x, y, z = self.mount["pivot"]
        turn = aim_rotation(az, el)
        direction = turn @ np.array([0.0, 0.0, -1.0])
        best, name = RANGE_M, None
        for lateral in self.mount.get("barrelLateralOffsetsM") or [0.0]:
            origin = np.array([y, -z, -x]) + turn @ np.array([lateral, 0.0, -self.mount["barrelLengthM"]])
            for part, tris, mid, reach in self.parts:
                along = float((mid - origin) @ direction)
                if along < -reach or np.linalg.norm(mid - origin - along * direction) > reach:
                    continue
                t = crew.raycast_triangles_closest(origin, direction, tris, 0.02, best)
                if t is not None and not self._is_thin(origin, direction, turn, tris):
                    best, name = t, part
            for part, mid, reach in self.discs:
                if abs(direction[2]) < 1e-9:
                    continue
                t = float((mid[2] - origin[2]) / direction[2])
                if 0.02 <= t < best and np.linalg.norm((origin + t * direction - mid)[:2]) <= reach:
                    best, name = t, part
        return name


    @staticmethod
    def _is_thin(origin: np.ndarray, direction: np.ndarray, turn: np.ndarray, tris: np.ndarray) -> bool:
        """True when lines half the least width to both sides, or above and below, miss the part."""
        for axis in (0, 1):
            step = turn[:, axis] * MIN_WIDTH_M / 2.0
            if all(crew.raycast_triangles_closest(origin + s * step, direction, tris, 0.0, RANGE_M) is None
                   for s in (-1.0, 1.0)):
                return True
        return False


def _middle(tris: np.ndarray) -> np.ndarray:
    points = tris.reshape(-1, 3)
    return (points.min(0) + points.max(0)) / 2.0


def _reach(offsets: np.ndarray) -> float:
    return float(np.linalg.norm(offsets.reshape(-1, 3), axis=1).max())


def check(aircraft: str) -> list[tuple[str, str, int, Counter]]:
    folder = AIRCRAFT / aircraft
    exterior = crew.load_glb_scene(folder / "model" / f"{aircraft}_lod0.glb")
    fixed_gear = '"retractable": false' in (folder / "aircraft.json").read_text(encoding="utf-8")
    rows = []
    for mount in json.loads((folder / "gunners.json").read_text(encoding="utf-8"))["mounts"]:
        airframe = Airframe(exterior, mount, fixed_gear)
        free = [a for a in aims(mount) if is_free(mount, *a)]
        rows.append((aircraft, mount["name"], len(free), Counter(n for a in free if (n := airframe.hit(*a)))))
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--aircraft", nargs="*", help="default: every aircraft with gunners.json")
    ap.add_argument("--verbose", action="store_true", help="also list the guns that pass")
    args = ap.parse_args()
    ids = args.aircraft or sorted(p.parent.name for p in AIRCRAFT.glob("*/gunners.json"))
    failed = False
    with ProcessPoolExecutor(max_workers=6) as pool:
        for rows in pool.map(check, ids):
            for aircraft, sid, tested, hits in rows:
                bad = bool(hits) or not tested
                failed |= bad
                why = "  " + ", ".join(f"{n} {k}" for n, k in hits.most_common(4)) if bad else ""
                if bad or args.verbose:
                    print(f"{'FAIL' if bad else 'ok  '} {aircraft} {sid}: "
                          f"{sum(hits.values())} of {tested} free aims hit the own airframe{why}")
    if not failed:
        print("GUN ARCS OK: no gun hits its own airframe")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
