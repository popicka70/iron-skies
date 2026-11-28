#!/usr/bin/env python3
"""Package optional terrain bundles for first-run download.

The full client ships with the committed Normandy sample. The continental
layers and mountain patches are large, so they are distributed as separate
``<id>.tar.xz`` archives with a manifest of sizes and SHA-256 hashes. The
matching ``fetch_terrain_bundle.py`` verifies and installs an archive.

    # package one bundle for testing
    python3 tools/package_terrain.py --bundle normandy-1944 \
        --out build/terrain

    # package every installed bundle (the ~10 GB local set)
    python3 tools/package_terrain.py --out build/terrain \
        --base-url https://example.invalid/iron-skies/terrain

    # package one world-structures bundle (spec 0010 P8)
    python3 tools/package_terrain.py --structures normandy-1944 \
        --out build/terrain

The runtime bundles are generated data; they stay out of git. Upload the
archives and manifest to the URL used by the installer/first-run helper.
Structure archives are deterministic: the same bundle bytes always produce the
same ``structures-<id>.tar.xz`` bytes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tarfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TERRAIN = ROOT / "game" / "assets" / "terrain"
SKIP_SUFFIXES = {".import", ".uid", ".tmp"}
SKIP_NAMES = {".DS_Store", "__pycache__"}
TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))


def bundle_ids(source: Path) -> list[str]:
    return sorted(
        path.name for path in source.iterdir()
        if path.is_dir() and (path / "meta.json").exists()
    )


def structure_ids(source: Path) -> list[str]:
    return sorted(
        path.parent.parent.name
        for path in source.glob("*/structures/manifest.json")
        if path.is_file()
    )


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def package_bundle(bundle: Path, out: Path) -> dict:
    archive = out / f"{bundle.name}.tar.xz"
    files = 0
    uncompressed = 0
    with tarfile.open(archive, "w:xz", preset=6) as tar:
        for path in sorted(bundle.rglob("*")):
            if not path.is_file() or path.suffix in SKIP_SUFFIXES:
                continue
            if any(part in SKIP_NAMES for part in path.parts):
                continue
            tar.add(path, arcname=str(path.relative_to(bundle)))
            files += 1
            uncompressed += path.stat().st_size
    return {
        "id": bundle.name,
        "file": archive.name,
        "bytes": archive.stat().st_size,
        "uncompressedBytes": uncompressed,
        "files": files,
        "sha256": sha256(archive),
    }


def structure_files(bundle: Path) -> list[Path]:
    """Bundle files to archive, sorted by their bundle-relative path."""
    files = [bundle / "manifest.json", bundle / "LICENSE-DATA.txt"]
    files.extend(sorted((bundle / "cells").glob("*.bin")))
    files.extend(sorted((bundle / "blocks").glob("*.bin")))
    landmarks = bundle / "landmarks.json"
    if landmarks.exists():
        files.append(landmarks)
    missing = [path for path in files if not path.is_file()]
    if missing:
        raise RuntimeError(
            "missing structure bundle file(s): "
            + ", ".join(str(path.relative_to(bundle)) for path in missing))
    return sorted(files, key=lambda path: path.relative_to(bundle).as_posix())


def package_structures(region: str, source: Path, out: Path) -> dict:
    """Archive ``<source>/<region>/structures`` as ``structures-<region>.tar.xz``.

    Members are rooted at ``<region>/structures/`` so extraction into the terrain
    root installs the bundle next to (not over) the same id's terrain files. The
    archive is deterministic: USTAR, sorted members, fixed metadata.
    """
    import check_structures

    bundle = source / region / "structures"
    manifest_path = bundle / "manifest.json"
    if not manifest_path.is_file():
        raise RuntimeError(f"{region}: {manifest_path} does not exist")
    issues = check_structures.check(manifest_path)
    if issues:
        raise RuntimeError(
            f"{region}: checker reports {len(issues)} issue(s); refusing to package")
    digest = check_structures.digest(manifest_path)[0]
    files = structure_files(bundle)
    archive = out / f"structures-{region}.tar.xz"
    with tarfile.open(archive, "w:xz", preset=6,
                      format=tarfile.USTAR_FORMAT) as tar:
        for path in files:
            arcname = f"{region}/structures/{path.relative_to(bundle).as_posix()}"
            info = tar.gettarinfo(str(path), arcname=arcname)
            info.type = tarfile.REGTYPE
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            info.mtime = 0
            info.mode = 0o644
            with path.open("rb") as handle:
                tar.addfile(info, handle)
    return {
        "kind": "structures",
        "id": region,
        "name": f"structures-{region}",
        "file": archive.name,
        "bytes": archive.stat().st_size,
        "uncompressedBytes": sum(path.stat().st_size for path in files),
        "files": len(files),
        "sha256": sha256(archive),
        "digest": digest,
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=TERRAIN)
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "terrain")
    parser.add_argument("--bundle", action="append", default=[],
                        help="terrain bundle id (repeatable); default all installed")
    parser.add_argument("--structures", action="append", default=[],
                        metavar="ID", help="structures region id (repeatable)")
    parser.add_argument("--structures-all", action="store_true",
                        help="package every installed structures bundle")
    parser.add_argument("--base-url", default="")
    args = parser.parse_args(argv)

    args.out.mkdir(parents=True, exist_ok=True)
    structures_mode = bool(args.structures or args.structures_all)
    selected = args.bundle
    if not selected and not structures_mode:
        selected = bundle_ids(args.source)
    entries = []
    failures = 0
    for index, bundle_id in enumerate(selected, start=1):
        bundle = args.source / bundle_id
        if not bundle.exists():
            print(f"[{index}/{len(selected)}] {bundle_id}: missing, skipping")
            continue
        print(f"[{index}/{len(selected)}] {bundle_id}: packaging ...")
        entry = package_bundle(bundle, args.out)
        entry["url"] = f"{args.base_url.rstrip('/')}/{entry['file']}" \
            if args.base_url else entry["file"]
        entries.append(entry)
        print(f"    {entry['bytes'] / 1_048_576:.1f} MiB compressed, "
              f"{entry['files']} files, {entry['sha256'][:12]}...")

    structure_selection = structure_ids(args.source) if args.structures_all \
        else sorted(set(args.structures))
    for index, region in enumerate(structure_selection, start=1):
        label = f"structures-{region}"
        print(f"[{index}/{len(structure_selection)}] {label}: packaging ...")
        try:
            entry = package_structures(region, args.source, args.out)
        except RuntimeError as error:
            print(f"    ERROR {error}", file=sys.stderr)
            failures += 1
            continue
        entry["url"] = f"{args.base_url.rstrip('/')}/{entry['file']}" \
            if args.base_url else entry["file"]
        entries.append(entry)
        ratio = entry["bytes"] / entry["uncompressedBytes"] \
            if entry["uncompressedBytes"] else 0.0
        print(f"    {entry['bytes'] / 1_048_576:.1f} MiB compressed "
              f"({ratio:.1%} of {entry['uncompressedBytes'] / 1_048_576:.1f} MiB), "
              f"{entry['files']} files, {entry['sha256'][:12]}...")
        print(f"    digest {entry['digest']}")

    manifest = {
        "version": 1,
        "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "baseUrl": args.base_url,
        "bundles": entries,
    }
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    total = sum(entry["bytes"] for entry in entries)
    print(f"Manifest: {args.out / 'manifest.json'} "
          f"({len(entries)} bundles, {total / 1_048_576:.1f} MiB)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
