"""Download and verify the world-structures sources for one theatre.

Sources (spec 0009, ADR-0011):

* the Geofabrik regional OSM PBF named in ``theatres/<id>/structures.toml``;
* the GHSL GHS-BUILT-S R2023A 1975-epoch 100 m tiles covering the theatre.

Files are cached under ``~/.cache/iron-skies/`` and pinned by exact file name
and SHA-256 in ``theatres/<id>/structures.lock.json``. A normal run downloads
missing files and verifies every hash; ``--repin`` resolves the current
Geofabrik snapshot and the GHSL tile set and rewrites the lock.

Usage:
    python3 tools/mapgen/fetch_structure_sources.py --theatre normandy-1944 [--repin]

Data: © OpenStreetMap contributors (ODbL 1.0); GHSL © European Union, CC BY 4.0.
"""

from __future__ import annotations

import argparse
import math
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from structures_common import CACHE, Theatre, load_theatre, sha256_file  # noqa: E402

USER_AGENT = "IronSkies/0.1 (terrain tooling)"
GEOFABRIK = "https://download.geofabrik.de"
GHSL_ROOT = ("https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GHSL/"
             "GHS_BUILT_S_GLOBE_R2023A")
# GHSL Mollweide (ESRI:54009) tiling: 1,000 km tiles, 1-based rows/columns.
GHSL_TILE_M = 1_000_000.0
GHSL_X0 = -18_041_000.0
GHSL_Y0 = 9_000_000.0


def open_url(url: str, method: str = "GET"):
    request = urllib.request.Request(
        url, method=method, headers={"User-Agent": USER_AGENT})
    return urllib.request.urlopen(request, timeout=120)


def download(url: str, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_suffix(destination.suffix + ".part")
    print(f"  downloading {url}")
    with open_url(url) as response, partial.open("wb") as handle:
        total = int(response.headers.get("Content-Length") or 0)
        done = 0
        while chunk := response.read(1 << 20):
            handle.write(chunk)
            done += len(chunk)
            if total:
                print(f"\r  {done / 1_048_576:7.1f} / {total / 1_048_576:.1f} MiB",
                      end="", flush=True)
    print()
    partial.replace(destination)


def resolve_geofabrik_snapshot(region: str) -> str:
    """Follow ``<region>-latest.osm.pbf`` to its dated snapshot file name."""
    name = region.rsplit("/", 1)[-1]
    url = f"{GEOFABRIK}/{region}/{name}-latest.osm.pbf"
    with open_url(url, method="HEAD") as response:
        final = response.geturl()
    return final.rsplit("/", 1)[-1]


def ghsl_tiles(theatre: Theatre) -> list[str]:
    from rasterio.warp import transform

    w, s, e, n = theatre.local_bounds()
    steps = 8
    xs, ys = [], []
    for i in range(steps + 1):
        for j in range(steps + 1):
            xs.append(theatre.origin_e + w + (e - w) * i / steps)
            ys.append(theatre.origin_n + s + (n - s) * j / steps)
    mx, my = transform(theatre.crs, "ESRI:54009", xs, ys)
    tiles = set()
    for x, y in zip(mx, my):
        column = math.floor((x - GHSL_X0) / GHSL_TILE_M) + 1
        row = math.floor((GHSL_Y0 - y) / GHSL_TILE_M) + 1
        tiles.add(f"R{row}_C{column}")
    return sorted(tiles)


def ghsl_url(product: str, version: str, tile: str) -> str:
    vtag = version.replace("-", "_")
    return (f"{GHSL_ROOT}/{product}/{version}/tiles/"
            f"{product}_{vtag}_{tile}.zip")


def fetch_osm(theatre: Theatre, lock: dict, repin: bool) -> None:
    region = theatre.config["osm"]["region"]
    entry = lock.get("osm", {})
    if repin or "file" not in entry:
        entry = {"region": region, "file": resolve_geofabrik_snapshot(region)}
    path = CACHE / "osm" / entry["file"]
    if not path.exists():
        url = f"{GEOFABRIK}/{region}/{entry['file']}"
        try:
            download(url, path)
        except Exception as error:  # noqa: BLE001 - explain the pin problem
            raise SystemExit(
                f"OSM snapshot {entry['file']} unavailable ({error}); "
                "Geofabrik keeps only recent snapshots: rerun with --repin")
    digest = sha256_file(path)
    if "sha256" in entry and entry["sha256"] != digest and not repin:
        raise SystemExit(f"{path}: SHA-256 {digest} != pinned {entry['sha256']}")
    entry["sha256"] = digest
    entry["bytes"] = path.stat().st_size
    lock["osm"] = entry
    print(f"OSM  {entry['file']}  {entry['bytes'] / 1_048_576:.1f} MiB  ok")


def fetch_ghsl(theatre: Theatre, lock: dict, repin: bool) -> None:
    product = theatre.config["ghsl"]["product"]
    version = theatre.config["ghsl"]["version"]
    entry = lock.get("ghsl", {})
    if repin or "tiles" not in entry:
        entry = {"product": product, "version": version,
                 "tiles": ghsl_tiles(theatre), "sha256": {}}
    for tile in entry["tiles"]:
        path = CACHE / "ghsl" / f"{product}_{tile}.zip"
        if not path.exists():
            download(ghsl_url(product, version, tile), path)
        digest = sha256_file(path)
        pinned = entry["sha256"].get(tile)
        if pinned and pinned != digest and not repin:
            raise SystemExit(f"{path}: SHA-256 {digest} != pinned {pinned}")
        entry["sha256"][tile] = digest
        print(f"GHSL {tile}  {path.stat().st_size / 1_048_576:.1f} MiB  ok")
    lock["ghsl"] = entry


def ghsl_paths(theatre: Theatre) -> list[Path]:
    lock = theatre.read_lock()
    product = lock["ghsl"]["product"]
    return [CACHE / "ghsl" / f"{product}_{tile}.zip"
            for tile in lock["ghsl"]["tiles"]]


def osm_path(theatre: Theatre) -> Path:
    return CACHE / "osm" / theatre.read_lock()["osm"]["file"]


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--theatre", required=True)
    parser.add_argument("--repin", action="store_true",
                        help="resolve current snapshots and rewrite the lock")
    args = parser.parse_args(argv)

    theatre = load_theatre(args.theatre)
    lock = theatre.read_lock()
    fetch_osm(theatre, lock, args.repin)
    fetch_ghsl(theatre, lock, args.repin)
    theatre.write_lock(lock)
    print(f"Lock: {theatre.lock_path.relative_to(theatre.lock_path.parents[2])}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
