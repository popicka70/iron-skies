"""Undercarriage motion from ``gear.json``: the same mathematics as ``game/scripts/LandingGearRigModel.cs``.

The builder (`tools/blender/build_gear.py`) and the audit (`tools/blender/audit_gear.py`) use this module, the game uses
the C# class. `tests/IronSkies.FlightModel.Tests/LandingGearRigTests.cs` compares both with stored poses.

Frame: the model frame of the GLB (+X starboard, +Y up, -Z nose), metres, degrees. ``t`` is 0 with the gear down and 1
with the gear up. Every node has an identity rest rotation and its origin in the pivot, so the pose of a node in its
parent is only ``Translate(pivot - parent pivot + dir * move(t)) * Rotate(axis, deg(t))``.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Sequence

import numpy as np

EPS = 1e-9


def track(keys: Sequence[Sequence[float]] | None, t: float) -> float:
    """Keyed value with an eased start and stop on every segment."""
    if not keys:
        return 0.0
    if t <= keys[0][0]:
        return float(keys[0][1])
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        if t < t1:
            x = (t - t0) / max(t1 - t0, EPS)
            return float(v0 + (v1 - v0) * x * x * (3.0 - 2.0 * x))
    return float(keys[-1][1])


def rotation(axis: Sequence[float], deg: float) -> np.ndarray:
    x, y, z = np.asarray(axis, float) / max(np.linalg.norm(axis), EPS)
    a = math.radians(deg)
    c, s, k = math.cos(a), math.sin(a), 1.0 - math.cos(a)
    return np.array(((c + x * x * k, x * y * k - z * s, x * z * k + y * s),
                     (y * x * k + z * s, c + y * y * k, y * z * k - x * s),
                     (z * x * k - y * s, z * y * k + x * s, c + z * z * k)))


def affine(r: np.ndarray, p: Sequence[float]) -> np.ndarray:
    m = np.eye(4)
    m[:3, :3], m[:3, 3] = r, p
    return m


def leg_time(leg: dict, t: float) -> float:
    """A leg that starts later (one side after the other) still ends at t = 1."""
    start, span = leg.get("start", 0.0), leg.get("span", 1.0)
    return min(1.0, max(0.0, (t - start) / max(span, EPS)))


def frame(u: np.ndarray, hinge: np.ndarray) -> np.ndarray:
    """Orthonormal columns (u, hinge made square to u, their cross product)."""
    n = hinge - u * float(hinge @ u)
    n = n / max(np.linalg.norm(n), EPS)
    return np.column_stack((u, n, np.cross(u, n)))


def link_pose(link: dict, end: np.ndarray, start: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray, float]:
    """Global poses of both halves of a link and the distance by which it cannot follow the leg.

    ``fold``: two bars from ``a`` (airframe) over the knee ``k`` to ``b`` (leg); the knee moves towards ``cross(hinge, u)``.
    ``slide``: a cylinder at ``a`` and a rod at ``b``, both on the line between the two.
    ``start`` is the pose of the part that carries ``a`` (relative to its rest pose); without it ``a`` is on the airframe.
    """
    a0, b0, hinge0 = (np.asarray(link[k], float) for k in ("a", "b", "hinge"))
    a, hinge = (a0, hinge0) if start is None else ((start @ np.append(a0, 1.0))[:3], start[:3, :3] @ hinge0)
    rest = b0 - a0
    now = end - a
    d = max(float(np.linalg.norm(now)), EPS)
    u, u0 = now / d, rest / max(np.linalg.norm(rest), EPS)
    if link["kind"] == "slide":
        r = frame(u, hinge) @ frame(u0, hinge0).T
        return affine(r, a), affine(r, end), 0.0
    k0 = np.asarray(link["k"], float)
    l1, l2 = float(np.linalg.norm(k0 - a0)), float(np.linalg.norm(b0 - k0))
    reach = min(max(d, abs(l1 - l2) + EPS), l1 + l2)
    along = (l1 * l1 - l2 * l2 + reach * reach) / (2.0 * reach)
    height = math.sqrt(max(l1 * l1 - along * along, 0.0))
    side = np.cross(frame(u, hinge)[:, 1], u)
    knee = a + u * along + side * height
    tip = a + u * reach
    first = frame((knee - a) / max(l1, EPS), hinge) @ frame((k0 - a0) / max(l1, EPS), hinge0).T
    second = frame((tip - knee) / max(l2, EPS), hinge) @ frame((b0 - k0) / max(l2, EPS), hinge0).T
    return affine(first, a), affine(second, knee), abs(d - reach)


def pose(leg: dict, t: float, squat: float = 0.0) -> tuple[dict[str, np.ndarray], dict[str, bool], float]:
    """Global transform and visibility of every node of one leg, and the largest error of its links.

    ``squat``: metres by which the ground pushes the wheel up; it only moves the oleo while the gear is down.
    """
    t = leg_time(leg, t)
    movers = leg["movers"]
    world: list[np.ndarray] = []
    out, shown = {}, {}
    for m in movers:
        pivot = np.asarray(m["pivot"], float)
        parent = m.get("parent", -1)
        base = np.asarray(movers[parent]["pivot"], float) if parent >= 0 else np.zeros(3)
        shift = np.asarray(m.get("dir", (0, 0, 0)), float) * track(m.get("move"), t)
        if "oleo" in m and squat > 0 and t < .02:
            d = np.asarray(m["oleo"]["dir"], float)
            shift = shift + d * min(squat / max(d[1], .5), m["oleo"]["max"])
        local = affine(rotation(m.get("axis", (1, 0, 0)), track(m.get("deg"), t)), pivot - base + shift)
        world.append(world[parent] @ local if parent >= 0 else local)
        out[m["node"]] = world[-1]
        shown[m["node"]] = (shown[movers[parent]["node"]] if parent >= 0 else True) and t < m.get("hide", 2.0)
    worst = 0.0
    for link in leg.get("links", ()):
        i = link["leg"]
        b = np.asarray(link["b"], float) - np.asarray(movers[i]["pivot"], float)
        end = (world[i] @ np.append(b, 1.0))[:3]
        k = link.get("from", -1)
        start = world[k] @ affine(np.eye(3), -np.asarray(movers[k]["pivot"], float)) if k >= 0 else None
        first, second, error = link_pose(link, end, start)
        out[link["node"]], out[link["node2"]] = first, second
        shown[link["node"]] = shown[link["node2"]] = t < link.get("hide", 2.0)
        worst = max(worst, error)
    return out, shown, worst


def load(path: str | Path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("version") != 1:
        raise ValueError(f"{path}: gear.json version {data.get('version')}")
    return data


FIXTURE = {"id": "mainR", "start": .1, "span": .9, "movers": [
    {"node": "GearMainR", "parent": -1, "pivot": [1.7, -.6, -1.6], "axis": [.0995, 0, -.995], "deg": [[.1, 0], [.9, 88]]},
    {"node": "GearOleoR", "parent": 0, "pivot": [1.75, -1.2, -1.65], "dir": [-.05, .998, .03], "move": [[.2, 0], [.8, .12]],
     "oleo": {"dir": [-.05, .998, .03], "max": .2}},
    {"node": "GearWheelR", "parent": 1, "pivot": [1.8, -1.7, -1.7]},
    {"node": "GearDoorR", "parent": -1, "airframe": True, "pivot": [.1, -.9, -1.6], "axis": [0, .05, -1],
     "deg": [[0, 0], [.12, 80], [.86, 80], [1, 0]], "hide": .98}],
    "links": [
        {"node": "GearBraceAR", "node2": "GearBraceBR", "kind": "fold", "leg": 0, "a": [1.1, -.6, -1.6], "b": [1.72, -1.1, -1.62],
         "k": [1.42, -.86, -1.6], "hinge": [0, 0, 1]},
        {"node": "GearJackAR", "node2": "GearJackBR", "kind": "slide", "leg": 0, "a": [.9, -.55, -1.5], "b": [1.71, -.8, -1.6],
         "hinge": [0, 0, 1]},
        {"node": "GearLinkAR", "node2": "GearLinkBR", "kind": "fold", "leg": 1, "from": 0, "a": [1.75, -1.0, -1.55],
         "b": [1.8, -1.6, -1.6], "k": [1.78, -1.3, -1.35], "hinge": [-1, 0, 0]}],
    "wheel": {"node": "GearWheelR", "axis": [1, 0, 0], "radius": .34}}


def write_fixture(path: Path) -> None:
    """Poses for the test of the C# class."""
    cases = []
    for t, squat in ((0, 0), (0, .15), (.25, 0), (.5, .15), (.77, 0), (1, 0)):
        world, shown, _ = pose(FIXTURE, t, squat)
        cases.append({"t": t, "squat": squat, "nodes": {n: [round(float(v), 5) for v in m[:3].ravel()] for n, m in world.items()},
                      "hidden": [n for n, s in shown.items() if not s]})
    path.write_text(json.dumps({"gear": {"version": 1, "legs": [FIXTURE]}, "cases": cases}, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    write_fixture(Path(__file__).resolve().parents[1] / "tests/IronSkies.FlightModel.Tests/Data/gear_poses.json")
