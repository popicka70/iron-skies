"""Shared helpers for the world-structures pipeline (spec 0009, ADR-0011).

All theatres share one UTM 30N origin, so local game metres are
``(easting - origin_e, northing - origin_n)`` for every bundle.
"""

from __future__ import annotations

import hashlib
import json
import tomllib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
THEATRES = ROOT / "theatres"
TERRAIN_ROOT = ROOT / "game" / "assets" / "terrain"
ERA_ROOT = Path(__file__).resolve().parent / "era"
CACHE = Path.home() / ".cache" / "iron-skies"


@dataclass(frozen=True)
class Theatre:
    id: str
    crs: str
    origin_e: float
    origin_n: float
    half_extent: float
    config: dict
    lock_path: Path

    @property
    def margin(self) -> float:
        return float(self.config.get("margin_m", 2000.0))

    @property
    def cell_size(self) -> float:
        return float(self.config.get("cell_size_m", 2000.0))

    @property
    def block_size(self) -> float:
        return float(self.config.get("block_size_m", 8000.0))

    def local_bounds(self) -> tuple[float, float, float, float]:
        """(west, south, east, north) in local metres, including the margin."""
        r = self.half_extent + self.margin
        return -r, -r, r, r

    def wgs84_bounds(self) -> tuple[float, float, float, float]:
        """(west, south, east, north) degrees enclosing the local bounds."""
        from rasterio.warp import transform

        w, s, e, n = self.local_bounds()
        xs = [self.origin_e + x for x in (w, e, w, e, 0.0, 0.0, w, e)]
        ys = [self.origin_n + y for y in (s, s, n, n, s, n, 0.0, 0.0)]
        lons, lats = transform(self.crs, "EPSG:4326", xs, ys)
        return min(lons), min(lats), max(lons), max(lats)

    def output_dir(self) -> Path:
        return TERRAIN_ROOT / self.id / "structures"

    def read_lock(self) -> dict:
        if self.lock_path.exists():
            return json.loads(self.lock_path.read_text())
        return {}

    def write_lock(self, lock: dict) -> None:
        self.lock_path.write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n")


def load_theatre(theatre_id: str) -> Theatre:
    config_path = THEATRES / theatre_id / "structures.toml"
    if not config_path.exists():
        raise SystemExit(f"{config_path} missing: theatre has no structures config")
    config = tomllib.loads(config_path.read_text())
    meta_path = TERRAIN_ROOT / theatre_id / "meta.json"
    if not meta_path.exists():
        raise SystemExit(f"{meta_path} missing: build the theatre terrain first")
    meta = json.loads(meta_path.read_text())
    return Theatre(
        id=theatre_id,
        crs=meta.get("crs", "EPSG:32630"),
        origin_e=float(meta["origin"]["easting"]),
        origin_n=float(meta["origin"]["northing"]),
        half_extent=float(meta["halfExtentMeters"]),
        config=config,
        lock_path=config_path.with_name("structures.lock.json"),
    )


def load_era(name: str) -> dict:
    path = ERA_ROOT / f"{name}.toml"
    if not path.exists():
        raise SystemExit(f"era rules {path} missing")
    return tomllib.loads(path.read_text())


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()
