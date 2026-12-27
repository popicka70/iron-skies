"""Stations of the main cockpit parts, compared with drawings and photos of the real aircraft.

The other checks find parts that collide, float or leave a hole. None of them notices a panel that stands
0.37 m too far aft and 0.13 m too high while everything around it fits (P-51D, owner report 2026-12-27).

``[[layout.item]]`` in ``cockpit_geometry.toml`` names the parts of one item and what it must measure::

    [[layout.item]]
    name = "airspeed indicator"
    objects = ["Airspeed dial"]      # or eye = true for the pilot's eye
    x_mid = [-0.208, 0.015]          # expected value and tolerance in metres
    source = "J 26 panorama, solved camera"

A key is an axis (x right, y forward, z up) and a measure of the bounding box of all matching parts:
``min``, ``max``, ``mid`` or ``size``.
"""

from __future__ import annotations

import numpy as np

from .mesh import Mesh
from .see_through import _named

MEASURES = {
    "min": lambda low, high: low,
    "max": lambda low, high: high,
    "mid": lambda low, high: (low + high) / 2,
    "size": lambda low, high: high - low,
}
KEYS = {f"{axis}_{name}": (index, name) for index, axis in enumerate("xyz") for name in MEASURES}
OTHER_KEYS = {"name", "objects", "eye", "source"}
MISSING_M = 0.5  # counted per expected value of an item that is not there


def measure(parts: list[Mesh], config: dict) -> dict:
    rows, excess = [], 0.0
    for item in config["layout"]["item"]:
        unknown = set(item) - OTHER_KEYS - set(KEYS)
        expected = {key: value for key, value in item.items() if key in KEYS}
        if unknown or not expected or ("objects" in item) == bool(item.get("eye")):
            raise ValueError(f"layout item {item.get('name')}: needs objects or eye, and only keys such as y_mid; "
                             f"unknown: {sorted(unknown)}")
        points = [np.asarray([config["pilot"]["eye_m"]], dtype=float)] if item.get("eye") else \
            [p.vertices for p in parts if _named(p.name, item["objects"]) and len(p.vertices)]
        if not points:
            rows += [{"item": item["name"], "key": key, "value": None, "expected": target, "off_mm": MISSING_M * 1000}
                     for key, (target, _) in expected.items()]
            excess += MISSING_M * len(expected)
            continue
        low = np.min([p.min(axis=0) for p in points], axis=0)
        high = np.max([p.max(axis=0) for p in points], axis=0)
        for key, (target, tolerance) in expected.items():
            axis, name = KEYS[key]
            value = float(MEASURES[name](low[axis], high[axis]))
            off = max(0.0, abs(value - target) - tolerance)
            excess += off
            if off > 0.0:
                rows.append({"item": item["name"], "key": key, "value": round(value, 3), "expected": target,
                             "off_mm": round(off * 1000, 1)})
    rows.sort(key=lambda row: -row["off_mm"])
    return {"problems": len(rows), "excess_mm": round(excess * 1000, 1),
            "values": sum(len(set(item) & set(KEYS)) for item in config["layout"]["item"]), "off": rows}
