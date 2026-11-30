"""Shared sea/water correction mask for terrain and the structure tools (spec 0010).

The terrain height sets store real negative heights for the Dutch polders, the
Fens and Romney Marsh, but also for the sea floor.  Height alone therefore
cannot decide water: a polder at -5 m is dry land, the IJsselmeer at -1 m is
water.  This module reads the committed correction mask produced by
``build_water_mask.py`` and applies the same three-state rule as the runtime:

* ``land``  — keep the real (negative) height;
* ``water`` — force the water surface (0 m for collision/estimates);
* ``unknown`` — fall back to the height rule (``height <= 0.5 m`` is water).

The mask only covers the Low Countries box, so a theatre outside it is
unaffected.  Missing mask file also means the historic height-only rule.
"""

from __future__ import annotations

import base64
import json
import zlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class WaterClass:
    UNKNOWN = 0
    LAND = 1
    WATER = 2


class WaterMask:
    """Point lookup over the committed correction grid plus 1944 overrides."""

    def __init__(self, payload: dict):
        self.id = str(payload.get("id", ""))
        self.cell_size = float(payload["cellSizeMeters"])
        west, south, east, north = (float(value) for value in payload["boundsLocalMeters"])
        self.west, self.south, self.east, self.north = west, south, east, north
        self.width = int(payload["width"])
        self.height = int(payload["height"])
        raw = zlib.decompress(base64.b64decode(payload["data"]))
        expected = self.width * self.height
        if len(raw) != expected:
            raise ValueError(
                f"water mask {self.id}: {len(raw)} cells, expected {expected}")
        self.grid = np.frombuffer(raw, dtype=np.uint8).reshape(self.height, self.width)
        self.overrides = []
        for override in payload.get("overrides", []):
            if override.get("kind") != "water":
                continue
            ring = override.get("ringLocalMeters") or []
            if len(ring) >= 3:
                self.overrides.append(
                    (str(override.get("name", "override")),
                     [(float(x), float(y)) for x, y in ring]))

    @classmethod
    def load(cls, path: Path | str) -> "WaterMask":
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))

    def covers(self, east: float, north: float) -> bool:
        return self.west <= east < self.east and self.south <= north < self.north

    def class_at(self, east: float, north: float) -> int:
        for _name, ring in self.overrides:
            if _inside(ring, east, north):
                return WaterClass.WATER
        if not self.covers(east, north):
            return WaterClass.UNKNOWN
        col = int((east - self.west) // self.cell_size)
        row = int((self.north - north) // self.cell_size)
        col = min(max(col, 0), self.width - 1)
        row = min(max(row, 0), self.height - 1)
        return int(self.grid[row, col])

    def is_water(self, east: float, north: float, height: float,
                 fallback_level: float = 0.5) -> bool:
        water_class = self.class_at(east, north)
        if water_class == WaterClass.WATER:
            return True
        if water_class == WaterClass.LAND:
            return False
        return height <= fallback_level

    def describe(self) -> str:
        return (f"{self.id} {self.width}×{self.height} @ {self.cell_size:g} m "
                f"({len(self.overrides)} era override(s))")


def _inside(ring: list[tuple[float, float]], x: float, y: float) -> bool:
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if ((yi > y) != (yj > y)) and (
                x < (xj - xi) * (y - yi) / (yj - yi) + xi):
            inside = not inside
        j = i
    return inside


_CACHE: dict[Path, WaterMask | None] = {}


def load(path: Path | str | None) -> WaterMask | None:
    if path is None:
        return None
    path = Path(path)
    if path in _CACHE:
        return _CACHE[path]
    mask = WaterMask.load(path) if path.exists() else None
    _CACHE[path] = mask
    return mask


def resolve_asset_path(value: str | None, repo_root: Path) -> Path | None:
    """Turn a ``res://assets/...`` meta value into a repository path."""
    if not value:
        return None
    if value.startswith("res://"):
        return repo_root / "game" / value[len("res://"):]
    candidate = Path(value)
    if candidate.is_absolute():
        return candidate
    return repo_root / candidate
