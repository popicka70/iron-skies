#!/usr/bin/env python3
"""Can a gunner see along the gun over the whole firing arc of the mount?

``check_crew_stations.py`` casts one ray, at the start aim, against the station model alone. That
passed the Pe-2 while a bulkhead of the *exterior* model closed the ventral hatch. This check moves
the gun over its arc and casts the line of sight from ``EyeTrack_<id>`` against the station and
against the LOD0 parts that the game still draws there. As in the game, back faces of ``airframe``
are culled and ``ExteriorHideCap/TurretYaw/TurretPitch_<id>`` and ``GunnerHead_<id>`` are hidden. The aircraft is judged in
flight: a tail wheel that retracts is not there. Aims inside an occlusion cone are skipped, because the
gun does not fire there.

    python3 tools/check_station_arcs.py [--aircraft pe2 ...] [--station ventral] [--verbose]

Exit 1 when a station listed in ``LIMITS`` is blocked over a larger share of its arc than its limit.
Other stations are reported only.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_crew_stations as crew  # noqa: E402

AIRCRAFT = crew.REPO_ROOT / crew.AIRCRAFT_REL
LIMITS = {
    ("pe2", "ventral"): 0.0,
    ("tu2", "ventral"): 0.0,
    ("il4", "ventral"): 0.0,
    ("he111-h16", "ventral"): 0.0,
    ("ju88-a4", "ventral"): 0.02,  # one aim of 62 crosses the belly aerial mast, 28 mm wide, 2.1 m behind the eye
    # What is left here is the aircraft's own tail, propeller and thin frames, seen in game (spec 0119).
    ("a20g", "dorsal"): 0.12,
    ("b25j", "top"): 0.04,
    ("b26b", "top"): 0.12,
    ("ju88-a4", "nose"): 0.40,  # the lens collar and glazing bars, each 24-30 mm wide
    ("ju88-a4", "dorsal_l"): 0.10,
    ("ju88-a4", "dorsal_r"): 0.10,
    ("b17g", "top"): 0.02,  # one aim crosses a propeller
    ("b17g", "tail"): 0.0,
    ("halifax-b3", "dorsal"): 0.0,
    ("halifax-b3", "tail"): 0.0,
    ("lancaster-b1", "nose"): 0.0,
    ("lancaster-b1", "mid_upper"): 0.0,
    ("lancaster-b1", "tail"): 0.0,
    ("wellington-bx", "nose"): 0.0,
    ("wellington-bx", "tail"): 0.0,
    ("tu2", "dorsal_fwd"): 0.05,  # the rails of the pilot's hood
    ("tu2", "dorsal_aft"): 0.0,
    ("pe2", "dorsal"): 0.04,  # the station's own hood sill
    ("il4", "dorsal"): 0.10,  # aerial wire, straight aft
    ("ju87d", "rear"): 0.17,  # aerial wire, tailplane and one canopy bow
    ("d3a1", "rear"): 0.10,  # dorsal radio aerial mast
    ("g4m1", "nose"): 0.05,
    ("g4m1", "dorsal"): 0.10,  # dorsal aerial mast ahead/aft
    ("g4m1", "waist_left"): 0.05,
    ("g4m1", "waist_right"): 0.05,
    ("g4m1", "tail"): 0.05,  # tail nav light at one aim
    ("b24j", "nose"): 0.15,  # the turret ring, 44 mm thick, at one elevation
    ("b24j", "tail"): 0.15,
    ("sm79", "dorsal"): 0.10,  # aft gobbo dorsal gun over fin/aerial wire
    ("sm79", "ventral"): 0.0,
    ("sm79", "waist_l"): 0.10,  # open waist hatch edge at extreme aft/fwd sweep
    ("sm79", "waist_r"): 0.10,
}
TAIL_LEG_STAYS_OUT = {"bf110-g4", "g4m1", "sm79"}  # `retractable` for the physics, but the drawn wheel stays down
AZ_STEPS, EL_STEPS = 9, 7
NEAR_M, FAR_M = 0.05, 12.0


def aim_rotation(az_deg: float, el_deg: float) -> np.ndarray:
    """glTF rotation of the gun: yaw about +Y, then pitch about +X (``BuildGimbalSafeMountBasis``)."""
    a, e = -math.radians(az_deg), math.radians(el_deg)
    yaw = np.array([[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]])
    pitch = np.array([[1, 0, 0], [0, math.cos(e), -math.sin(e)], [0, math.sin(e), math.cos(e)]])
    return yaw @ pitch


def front_facing(tris: np.ndarray, direction: np.ndarray) -> np.ndarray:
    normals = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    return tris[normals @ direction < 0.0]


def arc_aims(mount: dict) -> list[tuple[float, float]]:
    az0, az1 = mount["azimuth"]
    if az1 < az0:
        az1 += 360.0
    el0, el1 = mount["elevation"]
    cones = mount.get("occlusion", [])
    return [(az, el) for az in np.linspace(az0, az1, AZ_STEPS) for el in np.linspace(el0, el1, EL_STEPS)
            if crew.find_occluding_cone(crew.az_el_to_body_dir(az, el), cones) is None]


def tail_leg_vanishes(aircraft: str) -> bool:
    legs = json.loads((AIRCRAFT / aircraft / "aircraft.json").read_text(encoding="utf-8")).get("gear", [])
    return len(legs) > 2 and legs[2].get("retractable", True) and aircraft not in TAIL_LEG_STAYS_OUT


def nearest(parts: list[tuple[str, np.ndarray]], origin: np.ndarray, direction: np.ndarray) -> tuple[float, str | None]:
    best, name = FAR_M, None
    for part, tris in parts:
        t = crew.raycast_triangles_closest(origin, direction, tris, NEAR_M, best)
        if t is not None:
            best, name = t, part
    return best, name


def blocked_aims(stations: crew.GlbScene, exterior: crew.GlbScene, mount: dict,
                 tail_leg_up: bool = False) -> tuple[int, Counter]:
    """Number of aims tested, and what blocks the blocked ones."""
    sid = mount["name"]
    root, pitch, eye = (stations.first_node(n) for n in
                        (f"Station_{sid}_Root", f"TurretPitch_{sid}", f"EyeTrack_{sid}"))
    if root is None or pitch is None or eye is None:
        return 0, Counter()
    with_gun = stations.subtree_nodes(pitch)
    yaw = stations.first_node(f"TurretYaw_{sid}")
    turning = stations.subtree_nodes(yaw) - with_gun if yaw is not None else set()
    fixed = stations.subtree_nodes(root) - turning - with_gun
    hidden: set[int] = set()
    for prefix in ("ExteriorHideCap_", "ExteriorTurretYaw_", "ExteriorTurretPitch_", "GunnerHead_"):
        for n in exterior.name_to_indices.get(prefix + sid, []):
            hidden |= exterior.subtree_nodes(n)
    if tail_leg_up:
        for name, nodes in exterior.name_to_indices.items():
            if name.startswith("GearTail"):  # the leg, its jack, and its doors, which are flush when they are shut
                for n in nodes:
                    hidden |= exterior.subtree_nodes(n)
    parts = [(c.node_name, c.tris, False) for c in stations.opaque_chunks if c.node_idx in fixed]
    parts += [(c.node_name, c.tris, c.material_name.startswith("airframe"))
              for c in exterior.opaque_chunks if c.node_idx not in hidden]

    pivot = stations.world_mats[pitch][:3, 3]
    eye_local = (np.linalg.inv(stations.world_mats[pitch]) @ stations.world_mats[eye][:, 3])[:3]
    aims = arc_aims(mount)
    # Seat, sill and ammunition boxes turn with the turret but do not rise with the gun: cast in its frame.
    turret: dict[float, tuple[float, str | None]] = {}
    if turning:
        to_yaw = np.linalg.inv(stations.world_mats[yaw])
        carried = [(c.node_name, c.tris @ to_yaw[:3, :3].T + to_yaw[:3, 3])
                   for c in stations.opaque_chunks if c.node_idx in turning]
        yaw_pivot = (to_yaw @ stations.world_mats[pitch])[:3, 3]
        for el in {el for _, el in aims}:
            rot = aim_rotation(0.0, el)
            turret[el] = nearest(carried, yaw_pivot + rot @ eye_local, rot @ np.array([0.0, 0.0, -1.0]))
    hits: Counter = Counter()
    for az, el in aims:
        rot = aim_rotation(az, el)
        origin, direction = pivot + rot @ eye_local, rot @ np.array([0.0, 0.0, -1.0])
        best, name = turret.get(el, (FAR_M, None))
        for part, tris, culled in parts:
            t = crew.raycast_triangles_closest(
                origin, direction, front_facing(tris, direction) if culled else tris, NEAR_M, best)
            if t is not None:
                best, name = t, part
        if name:
            hits[name] += 1
    return len(aims), hits


def check(aircraft: str) -> list[tuple[str, str, int, Counter]]:
    model = AIRCRAFT / aircraft / "model"
    stations = crew.load_glb_scene(model / f"{aircraft}_stations.glb")
    exterior = crew.load_glb_scene(model / f"{aircraft}_lod0.glb")
    mounts = json.loads((AIRCRAFT / aircraft / "gunners.json").read_text(encoding="utf-8"))["mounts"]
    tail_up = tail_leg_vanishes(aircraft)
    return [(aircraft, m["name"], *blocked_aims(stations, exterior, m, tail_up)) for m in mounts]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--aircraft", nargs="*", help="default: every aircraft with a gunner station model")
    ap.add_argument("--station", help="only this mount name")
    ap.add_argument("--verbose", action="store_true", help="also name what blocks the view")
    args = ap.parse_args()
    ids = args.aircraft or sorted(
        p.parent.parent.name for p in AIRCRAFT.glob("*/model/*_stations.glb")
        if (p.parent.parent / "gunners.json").exists())
    failed = False
    with ProcessPoolExecutor(max_workers=6) as pool:
        for rows in pool.map(check, ids):
            for aircraft, sid, tested, hits in rows:
                if args.station and sid != args.station:
                    continue
                limit = LIMITS.get((aircraft, sid))
                share = sum(hits.values()) / tested if tested else 1.0
                bad = limit is not None and share > limit
                failed |= bad
                why = "  " + ", ".join(f"{n} {k}" for n, k in hits.most_common(4)) if args.verbose or bad else ""
                print(f"{'FAIL' if bad else 'ok  ' if limit is not None else 'info'} {aircraft} {sid}: "
                      f"line of sight blocked at {sum(hits.values())} of {tested} aims ({share:.0%}){why}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
