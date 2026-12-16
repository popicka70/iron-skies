#!/usr/bin/env python3
"""Fetch and cache open satellite canopy rasters (ESA WorldCover 10 m v200).

Downloads 3°x3° ESA WorldCover v200 (2021, CC BY 4.0) Cloud-Optimized GeoTIFFs
anonymously from AWS S3 into ``~/.cache/iron-skies/canopy/worldcover/`` using
the repository generic User-Agent. Cached tiles are reused across regions and
verified via SHA-256 checksums.

Usage:
    python3 tools/mapgen/fetch_canopy_sources.py --region england-southeast-1944
    python3 tools/mapgen/fetch_canopy_sources.py --bbox -1.8,50.5,1.6,51.7 --check
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from structures_common import CACHE, load_theatre  # noqa: E402

USER_AGENT = "IronSkies-reference-fetch/1.0 (open-source flight sim; contact via repo)"
WORLDCOVER_BASE_URL = (
    "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
    "ESA_WorldCover_10m_2021_v200_{tag}_Map.tif"
)
DEFAULT_CACHE_DIR = CACHE / "canopy" / "worldcover"
CHUNK_BYTES = 1 << 20


def format_tile_tag(lat_sw: int, lon_sw: int) -> str:
    """Format a 3x3 deg ESA WorldCover SW-corner tile code (e.g. N51W003)."""
    ns = "N" if lat_sw >= 0 else "S"
    ew = "E" if lon_sw >= 0 else "W"
    return f"{ns}{abs(lat_sw):02d}{ew}{abs(lon_sw):03d}"


def worldcover_tiles_for_bbox(
    west: float, south: float, east: float, north: float,
) -> list[str]:
    """Return sorted sorted 3x3 deg WorldCover tile tags overlapping a WGS84 box."""
    if east <= west or north <= south:
        raise ValueError(f"Invalid WGS84 bbox: {(west, south, east, north)}")
    # Nudge north/east inward slightly so exact multiples of 3 deg stay exact.
    lon0 = math.floor(west / 3.0) * 3
    lon1 = math.floor((east - 1e-9) / 3.0) * 3
    lat0 = math.floor(south / 3.0) * 3
    lat1 = math.floor((north - 1e-9) / 3.0) * 3
    tags: list[str] = []
    for lat in range(lat0, lat1 + 1, 3):
        if lat < -60 or lat > 81:
            continue
        for lon in range(lon0, lon1 + 1, 3):
            if lon < -180 or lon >= 180:
                continue
            tags.append(format_tile_tag(lat, lon))
    return sorted(tags)


def worldcover_url(tag: str) -> str:
    return WORLDCOVER_BASE_URL.format(tag=tag)


def tile_path(cache_dir: Path, tag: str) -> Path:
    return cache_dir / f"ESA_WorldCover_10m_2021_v200_{tag}_Map.tif"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK_BYTES):
            h.update(chunk)
    return h.hexdigest()


def _load_manifest(cache_dir: Path) -> dict[str, dict]:
    manifest_file = cache_dir / "sha256s.json"
    if manifest_file.is_file():
        return json.loads(manifest_file.read_text(encoding="utf-8"))
    return {}


def _save_manifest(cache_dir: Path, data: dict[str, dict]) -> None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    tmp = cache_dir / "sha256s.json.tmp"
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, cache_dir / "sha256s.json")


def ensure_worldcover_tiles(
    tags: list[str],
    cache_dir: Path = DEFAULT_CACHE_DIR,
    check_only: bool = False,
    force: bool = False,
) -> list[Path]:
    """Download missing WorldCover 3x3 deg COGs into cache_dir cleanly."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    manifest = _load_manifest(cache_dir)
    paths: list[Path] = []
    changed = False

    for tag in tags:
        dest = tile_path(cache_dir, tag)
        url = worldcover_url(tag)
        if dest.is_file() and not force:
            recorded = manifest.get(dest.name, {}).get("sha256")
            actual = _sha256(dest)
            if recorded is None:
                manifest[dest.name] = {"sha256": actual, "bytes": dest.stat().st_size, "url": url}
                changed = True
                paths.append(dest)
                print(f"[worldcover] indexed cached {dest.name} ({dest.stat().st_size >> 20} MiB)")
                continue
            if actual == recorded:
                paths.append(dest)
                print(f"[worldcover] ok {dest.name} ({dest.stat().st_size >> 20} MiB)")
                continue
            if check_only:
                raise RuntimeError(f"Checksum mismatch for {dest}: {actual} != {recorded}")
            print(f"[worldcover] checksum mismatch for {dest.name}, re-downloading")

        if check_only:
            req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
            try:
                with urllib.request.urlopen(req, timeout=20) as resp:
                    length = int(resp.headers.get("Content-Length") or 0)
                    print(f"[worldcover] remote ok {dest.name} ({length >> 20} MiB)")
            except urllib.error.HTTPError as err:
                if err.code == 404:
                    print(f"[worldcover] skip (ocean-only 404) {dest.name}")
                    continue
                raise
            continue

        tmp = dest.with_suffix(".tif.tmp")
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                expected = int(resp.headers.get("Content-Length") or 0)
                h = hashlib.sha256()
                total = 0
                with tmp.open("wb") as out:
                    while chunk := resp.read(CHUNK_BYTES):
                        out.write(chunk)
                        h.update(chunk)
                        total += len(chunk)
            if expected and total != expected:
                raise RuntimeError(f"Incomplete download for {dest.name}: {total} != {expected}")
            os.replace(tmp, dest)
            manifest[dest.name] = {"sha256": h.hexdigest(), "bytes": total, "url": url}
            changed = True
            paths.append(dest)
            print(f"[worldcover] downloaded {dest.name} ({total >> 20} MiB)")
        except urllib.error.HTTPError as err:
            if tmp.exists():
                tmp.unlink()
            if err.code == 404:
                # Sea-only 3x3 deg tiles do not exist in ESA WorldCover (no land).
                print(f"[worldcover] {dest.name}: 404 (open-sea tile, skipping)")
                continue
            raise
        except Exception:
            if tmp.exists():
                tmp.unlink()
            raise

    if changed:
        _save_manifest(cache_dir, manifest)
    return paths


def tiles_for_regions(region_ids: list[str]) -> list[str]:
    tags: set[str] = set()
    for rid in region_ids:
        theatre = load_theatre(rid)
        west, south, east, north = theatre.wgs84_bounds()
        tags.update(worldcover_tiles_for_bbox(west, south, east, north))
    return sorted(tags)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--region", action="append", default=[],
                        help="structures region id (repeatable)")
    parser.add_argument("--bbox", default=None,
                        help="WGS84 west,south,east,north box")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_CACHE_DIR)
    parser.add_argument("--check", action="store_true",
                        help="verify cached checksums and remote HEAD availability without downloading")
    parser.add_argument("--force", action="store_true",
                        help="re-download even when cached locally")
    args = parser.parse_args(argv)

    tags: set[str] = set()
    if args.region:
        tags.update(tiles_for_regions(args.region))
    if args.bbox:
        parts = [float(v) for v in args.bbox.split(",")]
        if len(parts) != 4:
            raise SystemExit("--bbox requires west,south,east,north")
        tags.update(worldcover_tiles_for_bbox(*parts))
    if not tags:
        raise SystemExit("Pass at least one --region or --bbox")

    sorted_tags = sorted(tags)
    print(f"[worldcover] tiles={sorted_tags}")
    ensure_worldcover_tiles(sorted_tags, cache_dir=args.out_dir, check_only=args.check, force=args.force)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
