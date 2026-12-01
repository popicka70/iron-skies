#!/usr/bin/env python3
"""Package optional terrain bundles for first-run download.

The full client ships with the committed Normandy sample. The continental
layers and mountain patches are large, so they are distributed as separate
``<id>.tar.xz`` archives with a manifest of sizes and SHA-256 hashes. The
matching ``fetch_terrain_bundle.py`` verifies and installs an archive.

    # package one bundle for testing
    python3 tools/package_terrain.py --bundle normandy-1944 \
        --out build/terrain

    # package every installed bundle and tile set not committed to git
    python3 tools/package_terrain.py --all-terrain --structures-all --jobs 6 \
        --out ~/.cache/iron-skies/content/content-2026.12.01 \
        --release-repo OWNER/REPO --release-tag content-2026.12.01

    # package one world-structures bundle (spec 0010 P8)
    python3 tools/package_terrain.py --structures normandy-1944 \
        --out build/terrain

The runtime bundles are generated data; they stay out of git (ADR-0013): the
archives are GitHub Release assets and ``content/manifest.json`` pins them.
Archives are reproducible (sorted USTAR members, fixed metadata); ``xz`` is used
only where a sample compresses below 85 %, otherwise plain ``.tar``. Bundles
larger than the part limit (1.8 GiB, below GitHub's 2 GiB asset limit) are split
into ``<id>.partNN-of-MM.tar[.xz]`` archives that extract into the same directory.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import lzma
import subprocess
import sys
import tarfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TERRAIN = ROOT / "game" / "assets" / "terrain"
SKIP_SUFFIXES = {".import", ".uid", ".tmp", ".part"}
SKIP_NAMES = {".DS_Store", "__pycache__", ".installed.json", "build-log.jsonl"}
# Structures live inside the region's terrain directory but are packaged on their
# own (``structures-<id>``); a terrain archive never contains them.
SKIP_TOP_DIRS = {"structures"}
# GitHub Release assets must stay below 2 GiB; parts are filled by uncompressed
# size so even an incompressible part stays below the limit.
PART_LIMIT_BYTES = 1_800 * 1_048_576
# xz is used only when a sample of the bundle compresses below this ratio.
XZ_RATIO = 0.85
MANIFEST_VERSION = 2
TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))


def bundle_ids(source: Path, include_tracked: bool = False) -> list[str]:
    """Terrain bundles (``meta.json``) and tile sets (``catalog.json``).

    Bundles committed to git (the Normandy sample, the overview) ship with a clone
    and are skipped unless ``include_tracked``.
    """
    ids = sorted(
        path.name for path in source.iterdir()
        if path.is_dir() and not path.is_symlink()
        and ((path / "meta.json").exists() or (path / "catalog.json").exists())
    )
    if include_tracked:
        return ids
    return [bundle_id for bundle_id in ids if not is_tracked(source / bundle_id)]


def is_tracked(bundle: Path) -> bool:
    try:
        result = subprocess.run(
            ["git", "-C", str(bundle), "ls-files", "--", "."],
            capture_output=True, text=True, check=False)
    except OSError:
        return False
    return result.returncode == 0 and bool(result.stdout.strip())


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


def terrain_files(bundle: Path) -> list[Path]:
    """Files of a terrain bundle, sorted by bundle-relative POSIX path."""
    files = []
    for path in bundle.rglob("*"):
        if not path.is_file() or path.suffix in SKIP_SUFFIXES:
            continue
        relative = path.relative_to(bundle)
        if relative.parts[0] in SKIP_TOP_DIRS:
            continue
        if any(part in SKIP_NAMES for part in relative.parts):
            continue
        files.append(path)
    return sorted(files, key=lambda path: path.relative_to(bundle).as_posix())


def choose_compression(files: list[Path], samples: int = 64,
                       sample_bytes: int = 65_536) -> str:
    """``"xz"`` if a deterministic sample of the files compresses well, else ``"none"``."""
    if not files:
        return "none"
    step = max(1, len(files) // samples)
    raw = bytearray()
    for path in files[::step][:samples]:
        with path.open("rb") as handle:
            raw += handle.read(sample_bytes)
    if not raw:
        return "none"
    ratio = len(lzma.compress(bytes(raw), preset=6)) / len(raw)
    return "xz" if ratio < XZ_RATIO else "none"


def split_parts(files: list[Path], limit: int = PART_LIMIT_BYTES) -> list[list[Path]]:
    """Fill parts in file order, each at most ``limit`` uncompressed bytes."""
    parts: list[list[Path]] = [[]]
    size = 0
    for path in files:
        length = path.stat().st_size
        if parts[-1] and size + length > limit:
            parts.append([])
            size = 0
        parts[-1].append(path)
        size += length
    return parts


def archive_name(stem: str, compression: str, index: int, count: int) -> str:
    suffix = ".tar.xz" if compression == "xz" else ".tar"
    if count == 1:
        return f"{stem}{suffix}"
    return f"{stem}.part{index:02d}-of-{count:02d}{suffix}"


def write_archive(archive: Path, members: list[tuple[Path, str]],
                  compression: str) -> dict:
    """Reproducible USTAR archive: given member order, uid/gid 0, mtime 0, 0644."""
    mode = "w:xz" if compression == "xz" else "w"
    options = {"preset": 6} if compression == "xz" else {}
    with tarfile.open(archive, mode, format=tarfile.USTAR_FORMAT, **options) as tar:
        for path, arcname in members:
            info = tar.gettarinfo(str(path), arcname=arcname)
            info.type = tarfile.REGTYPE
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            info.mtime = 0
            info.mode = 0o644
            with path.open("rb") as handle:
                tar.addfile(info, handle)
    return {"file": archive.name, "bytes": archive.stat().st_size,
            "sha256": sha256(archive)}


def _write_archive_job(job: tuple[str, list[tuple[str, str]], str]) -> dict:
    archive, members, compression = job
    return write_archive(Path(archive), [(Path(p), a) for p, a in members], compression)


def plan_bundle(bundle: Path, out: Path, limit: int = PART_LIMIT_BYTES) -> tuple[dict, list]:
    """Manifest entry skeleton and archive jobs for one terrain bundle."""
    files = terrain_files(bundle)
    compression = choose_compression(files)
    parts = split_parts(files, limit)
    jobs = []
    for index, part in enumerate(parts, start=1):
        name = archive_name(bundle.name, compression, index, len(parts))
        members = [(str(path), path.relative_to(bundle).as_posix()) for path in part]
        jobs.append((str(out / name), members, compression))
    entry = {
        "kind": "terrain",
        "id": bundle.name,
        "name": bundle.name,
        "compression": compression,
        "uncompressedBytes": sum(path.stat().st_size for path in files),
        "files": len(files),
    }
    return entry, jobs


def finish_entry(entry: dict, parts: list[dict]) -> dict:
    entry["parts"] = parts
    entry["bytes"] = sum(part["bytes"] for part in parts)
    if len(parts) == 1:  # version-1 installers read file/sha256
        entry["file"] = parts[0]["file"]
        entry["sha256"] = parts[0]["sha256"]
    return entry


def package_bundle(bundle: Path, out: Path, limit: int = PART_LIMIT_BYTES) -> dict:
    entry, jobs = plan_bundle(bundle, out, limit)
    return finish_entry(entry, [_write_archive_job(job) for job in jobs])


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
    compression = choose_compression(files)
    archive = out / archive_name(f"structures-{region}", compression, 1, 1)
    members = [(path, f"{region}/structures/{path.relative_to(bundle).as_posix()}")
               for path in files]
    part = write_archive(archive, members, compression)
    return finish_entry({
        "kind": "structures",
        "id": region,
        "name": f"structures-{region}",
        "compression": compression,
        "uncompressedBytes": sum(path.stat().st_size for path in files),
        "files": len(files),
        "digest": digest,
    }, [part])


def part_url(base_url: str, file: str) -> str:
    return f"{base_url.rstrip('/')}/{file}" if base_url else ""


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", type=Path, default=TERRAIN)
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "terrain")
    parser.add_argument("--bundle", action="append", default=[],
                        help="terrain bundle or tile-set id (repeatable); "
                             "default every installed bundle not committed to git")
    parser.add_argument("--all-terrain", action="store_true",
                        help="package every installed terrain bundle and tile set "
                             "(default when neither --bundle nor --structures* is given)")
    parser.add_argument("--include-tracked", action="store_true",
                        help="also package bundles committed to git")
    parser.add_argument("--structures", action="append", default=[],
                        metavar="ID", help="structures region id (repeatable)")
    parser.add_argument("--structures-all", action="store_true",
                        help="package every installed structures bundle")
    parser.add_argument("--base-url", default="",
                        help="plain HTTPS base for the parts (public hosting)")
    parser.add_argument("--release-repo", default="",
                        help="owner/repo of the GitHub release holding the parts")
    parser.add_argument("--release-tag", default="",
                        help="content release tag, e.g. content-2026.12.01")
    parser.add_argument("--part-limit-mib", type=int,
                        default=PART_LIMIT_BYTES // 1_048_576)
    parser.add_argument("--jobs", type=int, default=1,
                        help="archives written in parallel (one CPU each)")
    args = parser.parse_args(argv)

    args.out.mkdir(parents=True, exist_ok=True)
    limit = args.part_limit_mib * 1_048_576
    structures_mode = bool(args.structures or args.structures_all)
    selected = list(args.bundle)
    if args.all_terrain or (not selected and not structures_mode):
        selected = sorted(set(selected) | set(
            bundle_ids(args.source, args.include_tracked)))
    if args.release_tag and not args.base_url and args.release_repo:
        args.base_url = (f"https://github.com/{args.release_repo}/releases/download/"
                         f"{args.release_tag}")

    entries = []
    failures = 0
    plans = []
    for bundle_id in selected:
        bundle = args.source / bundle_id
        if not bundle.is_dir():
            print(f"{bundle_id}: missing, skipping")
            continue
        entry, jobs = plan_bundle(bundle, args.out, limit)
        print(f"{bundle_id}: {entry['files']} files, "
              f"{entry['uncompressedBytes'] / 1_048_576:.1f} MiB, "
              f"{entry['compression']}, {len(jobs)} part(s)")
        plans.append((entry, jobs))

    all_jobs = [job for _entry, jobs in plans for job in jobs]
    started = time.monotonic()
    if args.jobs > 1 and len(all_jobs) > 1:
        with ProcessPoolExecutor(max_workers=args.jobs) as pool:
            results = list(pool.map(_write_archive_job, all_jobs))
    else:
        results = [_write_archive_job(job) for job in all_jobs]
    cursor = 0
    for entry, jobs in plans:
        parts = results[cursor:cursor + len(jobs)]
        cursor += len(jobs)
        for part in parts:
            part["url"] = part_url(args.base_url, part["file"])
        entries.append(finish_entry(entry, parts))
        print(f"  {entry['id']}: {entry['bytes'] / 1_048_576:.1f} MiB packed "
              f"({entry['bytes'] / max(1, entry['uncompressedBytes']):.1%})")
    if all_jobs:
        print(f"terrain archives written in {time.monotonic() - started:.0f} s")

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
        for part in entry["parts"]:
            part["url"] = part_url(args.base_url, part["file"])
        entries.append(entry)
        ratio = entry["bytes"] / entry["uncompressedBytes"] \
            if entry["uncompressedBytes"] else 0.0
        print(f"    {entry['bytes'] / 1_048_576:.1f} MiB packed "
              f"({ratio:.1%} of {entry['uncompressedBytes'] / 1_048_576:.1f} MiB), "
              f"{entry['files']} files, {entry['compression']}, "
              f"{entry['parts'][0]['sha256'][:12]}...")
        print(f"    digest {entry['digest']}")

    manifest = {
        "version": MANIFEST_VERSION,
        "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "baseUrl": args.base_url,
        "bundles": entries,
    }
    if args.release_tag:
        manifest["release"] = {"repo": args.release_repo, "tag": args.release_tag}
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    total = sum(entry["bytes"] for entry in entries)
    count = sum(len(entry["parts"]) for entry in entries)
    print(f"Manifest: {args.out / 'manifest.json'} "
          f"({len(entries)} bundles, {count} files, {total / 1_048_576:.1f} MiB)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
