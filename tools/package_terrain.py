#!/usr/bin/env python3
"""Package optional terrain bundles for first-run download.

The full client ships with the committed Normandy sample. The continental
layers, mountain patches and tile sets are large, so they are distributed as
separate reproducible archives with a manifest of sizes and SHA-256 hashes. The
matching ``fetch_terrain_bundle.py`` verifies and installs an archive.

    # package one bundle for testing
    python3 tools/package_terrain.py --bundle normandy-1944 \
        --out build/terrain

    # package every installed bundle and tile set not committed to git
    python3 tools/package_terrain.py --all-terrain --structures-all --jobs 6 \
        --out ~/.cache/iron-skies/content/content-2026.12.03 \
        --release-repo OWNER/REPO --release-tag content-2026.12.03 \
        --previous content/manifest.json

    # package one world-structures bundle (spec 0010 P8)
    python3 tools/package_terrain.py --structures normandy-1944 \
        --out build/terrain

    # package a generated water-only bundle (spec 0014)
    python3 tools/package_terrain.py --bundle water-paris-1944 \
        --out build/terrain

The runtime bundles are generated data; they stay out of git (ADR-0013): the
archives are GitHub Release assets and ``content/manifest.json`` pins them.

Archives are reproducible (sorted USTAR members, fixed metadata); ``xz`` is used
only where a sample compresses below 85 %, otherwise plain ``.tar``. Large packs
are cut into **spatial shards** whose membership depends only on file names:

* tile sets: ``(tile_x // 4, tile_y // 4)``; a tile's height file and ortho
  image share one shard, other files (catalog, licence) form ``meta``;
* structures: cells are keyed by their 8 km block, then blocks grouped in
  8 x 8 super-blocks (64 km), so a block and the 2 km cells under it stay
  together;
* small bundles (a single mountain patch, 250 m/500 m layer, structures region
  under ~100 MiB) stay one archive.

Shard names are stable across releases: ``<bundle-id>.<shard-key>.tar[.xz]`` or
``structures-<region>.<shard-key>.tar[.xz]``; ``meta.tar`` holds everything that
does not match a tile/cell name. A part larger than the safety limit is split
into ``.partNN-of-MM`` files.

Manifest version 3 records ``tag``/``url`` per part, a member count plus a
SHA-256 of the sorted member list, and (when a ``*.jpg.bin`` is byte-identical
to its ``*.jpg`` sibling) the list of files the installer must recreate. The
packager can reuse unchanged parts from a previous manifest: the archive bytes
are reproducible, so an unchanged shard keeps the earlier part's tag and URL.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import re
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
MANIFEST_VERSION = 3
# Spatial shard sizes (see the module docstring). The 30 m set is already
# compressed (.r16z + JPEG), so G=4 gives ~30 MiB archives; the 90 m set is raw
# .r16 and xz shrinks it to ~25 %, so G=8 keeps the archives ~11-15 MiB.
TILE_SHARD_G = 4
TILE_SHARD_G_BY_BUNDLE = {"europe-90m-tiles-1944": 8}
STRUCTURE_SHARD_K = 8     # 8 x 8 blocks = 64 km super-blocks
SMALL_BUNDLE_BYTES = 100 * 1_048_576
# ``tiles/tile_07_58.r16z`` and ``ortho/tile_07_58.jpg``.
TILE_MEMBER = re.compile(r"^(?:tiles|ortho)/tile_(-?\d+)_(-?\d+)\.[^/]+$")
# ``cells/c_1_2.bin`` / ``blocks/b_0_-1.bin``.
STRUCTURE_MEMBER = re.compile(r"^(?:cells/c_|blocks/b_)(-?\d+)_(-?\d+)\.bin$")
BAKED_LOD_MEMBER = re.compile(r"^tiles/b_(-?\d+)_(-?\d+)\.jpg\.bin$")
TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))


def bundle_ids(source: Path, include_tracked: bool = False) -> list[str]:
    """Terrain bundles, tile sets, and optional ``water-*`` bundles.

    Bundles committed to git (the Normandy sample, the overview) ship with a clone
    and are skipped unless ``include_tracked``.
    """
    ids = sorted(
        path.name for path in source.iterdir()
        if path.is_dir() and not path.is_symlink()
        and ((path / "meta.json").exists() or (path / "catalog.json").exists()
             or (path.name.startswith("water-") and (path / "water/manifest.json").is_file())
             or (path.name.startswith("baked-lod-") and (path / "manifest.json").is_file()))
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


def members_sha256(members: list[str]) -> str:
    """Aggregate hash of the sorted logical (installed) member list."""
    return hashlib.sha256("\n".join(sorted(members)).encode("utf-8")).hexdigest()


def same_bytes(first: Path, second: Path) -> bool:
    if first.stat().st_size != second.stat().st_size:
        return False
    with first.open("rb") as left, second.open("rb") as right:
        while True:
            a = left.read(1 << 20)
            b = right.read(1 << 20)
            if a != b:
                return False
            if not a:
                return True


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


def dedup_jpg_bin(bundle: Path, files: list[Path]) -> tuple[list[Path], list[Path]]:
    """Drop ``*.jpg.bin`` files identical to their ``*.jpg`` sibling.

    Returns ``(archived, recreated)``. A pair that differs is packed twice, so
    the installer can always copy the sibling for the recreated list.
    """
    archived: list[Path] = []
    recreated: list[Path] = []
    for path in files:
        if path.name.endswith(".jpg.bin"):
            sibling = path.with_name(path.name[:-4])
            if sibling.is_file() and same_bytes(path, sibling):
                recreated.append(path)
                continue
        archived.append(path)
    return archived, recreated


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


def tile_shard_g(bundle_id: str) -> int:
    """Tiles per shard edge for a tile set (4 for 30 m, 8 for raw 90 m)."""
    return TILE_SHARD_G_BY_BUNDLE.get(bundle_id, TILE_SHARD_G)


def shard_key(kind: str, relative: str, tile_g: int = TILE_SHARD_G) -> str:
    """Stable spatial shard key for a bundle-relative path.

    ``tiles/tile_07_58.r16z`` -> ``s01_14`` (G = 4); ``cells/c_1_2.bin`` and
    ``blocks/b_0_0.bin`` both land in ``b0_0`` for K = 8. Everything else is
    ``meta``.
    """
    if kind == "structures":
        match = STRUCTURE_MEMBER.match(relative)
        if not match:
            return "meta"
        x, y = int(match.group(1)), int(match.group(2))
        if relative.startswith("cells/"):
            x, y = x // 4, y // 4   # 2 km cells under their 8 km block
        return f"b{x // STRUCTURE_SHARD_K:02d}_{y // STRUCTURE_SHARD_K:02d}"
    lod_match = BAKED_LOD_MEMBER.match(relative)
    if lod_match:
        bx, by = int(lod_match.group(1)), int(lod_match.group(2))
        if bx < 48:
            return "west"
        if bx < 168 and by >= -24:
            return "central-nordic"
        return "med-east"
    match = TILE_MEMBER.match(relative)
    if not match:
        return "meta"
    x, y = int(match.group(1)), int(match.group(2))
    return f"s{x // tile_g:02d}_{y // tile_g:02d}"


def is_tiled(files: list[Path], bundle: Path) -> bool:
    for path in files:
        rel = path.relative_to(bundle).as_posix()
        if TILE_MEMBER.match(rel) or BAKED_LOD_MEMBER.match(rel):
            return True
    return False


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


def _shard_stem(prefix: str, key: str | None) -> str:
    return f"{prefix}.{key}" if key else prefix


def _plan_shards(prefix: str, kind: str, tiled: bool, items: list[dict],
                 out: Path, limit: int,
                 tile_g: int = TILE_SHARD_G) -> tuple[list[dict], list[dict]]:
    """Group archived items into shards and plan their archive jobs.

    An item is ``{"path", "relative", "arcname"}``; ``recreated`` lists paths
    whose ``.jpg.bin`` was de-duplicated (same shard as their ``.jpg``).
    """
    groups: dict[str | None, list[dict]] = {}
    for item in items:
        key = shard_key(kind, item["relative"], tile_g) if tiled else None
        groups.setdefault(key, []).append(item)
    # meta last so tile/cell shards are written first (upload order is by size).
    keys = sorted(groups, key=lambda key: (key == "meta", key or ""))

    jobs: list[dict] = []
    parts: list[dict] = []
    for key in keys:
        group = groups[key]
        compression = choose_compression([item["path"] for item in group])
        chunked = split_parts([item["path"] for item in group], limit)
        position = 0
        stem = _shard_stem(prefix, key)
        for index, chunk in enumerate(chunked, start=1):
            chunk_items = group[position:position + len(chunk)]
            position += len(chunk)
            name = archive_name(stem, compression, index, len(chunked))
            archived = [(str(item["path"]), item["arcname"]) for item in chunk_items]
            logical = [item["arcname"] for item in chunk_items]
            recreate = [item["recreate_arcname"] for item in chunk_items
                        if item.get("recreate")]
            logical.extend(recreate)
            meta = {
                "file": name,
                "members": len(logical),
                "membersSha256": members_sha256(logical),
            }
            if recreate:
                meta["recreate"] = sorted(recreate)
            jobs.append((str(out / name), archived, compression))
            parts.append(meta)
    return parts, jobs


def plan_bundle(bundle: Path, out: Path,
                limit: int = PART_LIMIT_BYTES) -> tuple[dict, list[dict]]:
    """Manifest entry skeleton and archive jobs for one terrain bundle."""
    files = terrain_files(bundle)
    archived, recreated = dedup_jpg_bin(bundle, files)
    # The recreated ``.jpg.bin`` belongs to the shard of its ``.jpg`` sibling.
    recreated_siblings = {path.with_name(path.name[:-4]) for path in recreated}
    items = []
    for path in archived:
        relative = path.relative_to(bundle).as_posix()
        recreate = path in recreated_siblings
        items.append({"path": path, "relative": relative, "arcname": relative,
                      "recreate": recreate,
                      "recreate_arcname": relative + ".bin" if recreate else None})
    # A small non-tiled bundle stays one archive.
    tiled = is_tiled(files, bundle)
    parts, jobs = _plan_shards(bundle.name, "terrain", tiled, items, out, limit,
                               tile_g=tile_shard_g(bundle.name))
    entry = {
        "kind": "terrain",
        "id": bundle.name,
        "name": bundle.name,
        "compression": _compression_summary(parts, jobs),
        "uncompressedBytes": sum(path.stat().st_size for path in files),
        "files": len(archived) + len(recreated),
    }
    return entry, [{"job": job, "meta": meta} for job, meta in zip(jobs, parts)]


def _compression_summary(parts: list[dict], jobs: list[tuple]) -> str:
    kinds = {compression for _archive, _members, compression in jobs}
    if not kinds:
        return "none"
    if len(kinds) == 1:
        return kinds.pop()
    return "mixed"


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


def plan_structures(region: str, source: Path, out: Path,
                    limit: int = PART_LIMIT_BYTES) -> tuple[dict, list[dict]]:
    """Plan a ``structures-<region>`` pack, sharded unless it is small."""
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
    total = sum(path.stat().st_size for path in files)
    items = []
    for path in files:
        relative = path.relative_to(bundle).as_posix()
        items.append({"path": path, "relative": relative,
                      "arcname": f"{region}/structures/{relative}"})
    # A region under ~100 MiB stays a single archive (Normandy is 9 MiB).
    sharded = total >= SMALL_BUNDLE_BYTES
    parts, jobs = _plan_shards(f"structures-{region}", "structures", sharded,
                               items, out, limit)
    entry = {
        "kind": "structures",
        "id": region,
        "name": f"structures-{region}",
        "compression": _compression_summary(parts, jobs),
        "uncompressedBytes": total,
        "files": len(files),
        "digest": digest,
    }
    return entry, [{"job": job, "meta": meta} for job, meta in zip(jobs, parts)]


def finish_entry(entry: dict, parts: list[dict]) -> dict:
    entry["parts"] = parts
    entry["bytes"] = sum(part["bytes"] for part in parts)
    if len(parts) == 1:  # version-1 installers read file/sha256
        entry["file"] = parts[0]["file"]
        entry["sha256"] = parts[0]["sha256"]
    return entry


def package_bundle(bundle: Path, out: Path, limit: int = PART_LIMIT_BYTES) -> dict:
    entry, plans = plan_bundle(bundle, out, limit)
    return finish_entry(entry, [_build_part(plan) for plan in plans])


def _build_part(plan: dict) -> dict:
    part = _write_archive_job(plan["job"])
    part.update(plan["meta"])
    return part


def package_structures(region: str, source: Path, out: Path,
                       limit: int = PART_LIMIT_BYTES) -> dict:
    """Archive ``<source>/<region>/structures`` into shards under ``structures-<region>``.

    Members are rooted at ``<region>/structures/`` so extraction into the terrain
    root installs the bundle next to (not over) the same id's terrain files. The
    archives are deterministic: USTAR, sorted members, fixed metadata.
    """
    entry, plans = plan_structures(region, source, out, limit)
    return finish_entry(entry, [_build_part(plan) for plan in plans])


def part_url(base_url: str, file: str) -> str:
    return f"{base_url.rstrip('/')}/{file}" if base_url else ""


def entry_parts(entry: dict) -> list[dict]:
    """Parts of an entry: version 3/2 ``parts`` or version 1 ``file``."""
    if entry.get("parts"):
        return entry["parts"]
    return [{"file": entry.get("file"), "sha256": entry.get("sha256"),
             "bytes": entry.get("bytes"), "url": entry.get("url", "")}]


def previous_parts(previous: dict) -> dict[str, dict]:
    """Index a previous manifest's parts by SHA-256 (and remember their tag/url)."""
    index: dict[str, dict] = {}
    release = previous.get("release") or {}
    default_tag = release.get("tag", "")
    base_url = previous.get("baseUrl", "")
    for entry in previous.get("bundles", []):
        for part in entry_parts(entry):
            digest = part.get("sha256")
            if not digest:
                continue
            tag = part.get("tag") or default_tag
            url = part.get("url") or part_url(base_url, part["file"])
            index.setdefault(digest, []).append(
                {"tag": tag, "url": url, "bytes": part.get("bytes"),
                 "file": part["file"]})
    return index


def apply_reuse(entries: list[dict], previous: dict | None, tag: str,
                base_url: str) -> dict:
    """Annotate every part with ``tag``/``url``, reusing unchanged previous parts.

    Matching uses SHA-256 and (when the previous manifest has it) size. Returns a
    summary of the upload plan. Reused parts keep the previous tag/URL, so the
    installer downloads them from the release that already holds those bytes.
    """
    index = previous_parts(previous) if previous else {}
    reused = []
    upload = []
    for entry in entries:
        for part in entry["parts"]:
            digest = part.get("sha256")
            candidates = index.get(digest, [])
            match = next(
                (candidate for candidate in candidates
                 if candidate["file"] == part["file"]
                 and candidate["bytes"] in (None, part.get("bytes"))
                 and candidate["tag"]), None)
            if match is not None:
                part["tag"] = match["tag"]
                part["url"] = match["url"] or part_url(base_url, part["file"])
                reused.append({"file": part["file"], "bytes": part["bytes"],
                               "tag": part["tag"]})
            else:
                part["tag"] = tag
                part["url"] = part_url(base_url, part["file"])
                upload.append({"file": part["file"], "bytes": part["bytes"],
                               "sha256": part.get("sha256"), "tag": tag})
    upload.sort(key=lambda item: (item["bytes"], item["file"]))
    return {
        "tag": tag,
        "assetCount": sum(len(entry["parts"]) for entry in entries),
        "upload": upload,
        "reused": reused,
        "uploadBytes": sum(item["bytes"] for item in upload),
        "reusedBytes": sum(item["bytes"] for item in reused),
    }


def verify_reused(plan: dict, repo: str, mode: str) -> None:
    """Check reused parts still exist on their release with the recorded size.

    ``mode`` is ``skip``, ``warn`` (missing releases are a warning, used by dry
    runs whose previous tag was never uploaded) or ``strict``.
    """
    if mode == "skip" or not plan["reused"]:
        return
    tags: dict[str, dict[str, int]] = {}
    for item in plan["reused"]:
        tag = item["tag"]
        if tag in tags:
            continue
        assets: dict[str, int] = {}
        try:
            result = subprocess.run(
                ["gh", "release", "view", tag, "--repo", repo, "--json", "assets",
                 "-q", ".assets[] | [.name, .size] | @tsv"],
                capture_output=True, text=True, check=False)
        except OSError as error:
            result = None
            message = str(error)
        else:
            message = result.stderr.strip() or f"gh exited {result.returncode}"
        if result is None or result.returncode != 0:
            text = f"reused release {tag} is not readable: {message}"
            if mode == "warn":
                print(f"warning: {text}", file=sys.stderr)
                tags[tag] = {}
                continue
            raise RuntimeError(text)
        for line in result.stdout.splitlines():
            if not line.strip():
                continue
            name, size = line.split("\t")
            assets[name] = int(size)
        tags[tag] = assets
    missing = []
    for item in plan["reused"]:
        assets = tags.get(item["tag"], {})
        if assets.get(item["file"]) != item["bytes"]:
            missing.append(f"{item['file']} on {item['tag']}")
    if missing:
        text = ("reused part(s) missing or resized on their release: "
                + ", ".join(missing[:10]))
        if mode == "warn":
            print(f"warning: {text}", file=sys.stderr)
            return
        raise RuntimeError(text)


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
                        help="content release tag, e.g. content-2026.12.03")
    parser.add_argument("--previous", type=Path, default=None,
                        help="previous manifest whose unchanged parts are reused")
    parser.add_argument("--verify-reused", choices=("skip", "warn", "strict"),
                        default="skip",
                        help="check reused parts on their release before writing "
                             "the manifest (publish passes warn/strict)")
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
        entry, bundle_plans = plan_bundle(bundle, args.out, limit)
        print(f"{bundle_id}: {entry['files']} files, "
              f"{entry['uncompressedBytes'] / 1_048_576:.1f} MiB, "
              f"{entry['compression']}, {len(bundle_plans)} shard(s)")
        plans.append((entry, bundle_plans))

    all_plans = [plan for _entry, bundle_plans in plans for plan in bundle_plans]
    started = time.monotonic()
    all_jobs = [plan["job"] for plan in all_plans]
    if args.jobs > 1 and len(all_jobs) > 1:
        with ProcessPoolExecutor(max_workers=args.jobs) as pool:
            results = list(pool.map(_write_archive_job, all_jobs))
    else:
        results = [_write_archive_job(job) for job in all_jobs]
    cursor = 0
    for entry, bundle_plans in plans:
        parts = []
        for plan in bundle_plans:
            part = results[cursor]
            cursor += 1
            part.update(plan["meta"])
            parts.append(part)
        entries.append(finish_entry(entry, parts))
        print(f"  {entry['id']}: {entry['bytes'] / 1_048_576:.1f} MiB packed "
              f"({entry['bytes'] / max(1, entry['uncompressedBytes']):.1%})")
    if all_jobs:
        print(f"archives written in {time.monotonic() - started:.0f} s")

    structure_selection = structure_ids(args.source) if args.structures_all \
        else sorted(set(args.structures))
    for index, region in enumerate(structure_selection, start=1):
        label = f"structures-{region}"
        print(f"[{index}/{len(structure_selection)}] {label}: packaging ...")
        try:
            entry, region_plans = plan_structures(region, args.source, args.out, limit)
            parts = [_build_part(plan) for plan in region_plans]
            entry = finish_entry(entry, parts)
        except RuntimeError as error:
            print(f"    ERROR {error}", file=sys.stderr)
            failures += 1
            continue
        entries.append(entry)
        ratio = entry["bytes"] / entry["uncompressedBytes"] \
            if entry["uncompressedBytes"] else 0.0
        print(f"    {entry['bytes'] / 1_048_576:.1f} MiB packed "
              f"({ratio:.1%} of {entry['uncompressedBytes'] / 1_048_576:.1f} MiB), "
              f"{entry['files']} files, {entry['compression']}, "
              f"{len(entry['parts'])} shard(s)")
        print(f"    digest {entry['digest']}")

    previous = None
    if args.previous is not None:
        previous = json.loads(args.previous.read_text(encoding="utf-8"))
    plan = apply_reuse(entries, previous, args.release_tag, args.base_url)
    verify_reused(plan, args.release_repo, args.verify_reused)

    manifest = {
        "version": MANIFEST_VERSION,
        "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "baseUrl": args.base_url,
        "bundles": entries,
    }
    if args.release_tag:
        manifest["release"] = {"repo": args.release_repo, "tag": args.release_tag}
    manifest_path = args.out / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    (args.out / "upload-plan.json").write_text(
        json.dumps(plan, indent=2) + "\n", encoding="utf-8")

    parts = [part for entry in entries for part in entry["parts"]]
    total = sum(part["bytes"] for part in parts)
    largest = max(part["bytes"] for part in parts) if parts else 0
    print(f"Manifest: {manifest_path} "
          f"({len(entries)} packs, {len(parts)} shards, {total / 1_048_576:.1f} MiB, "
          f"{manifest_path.stat().st_size / 1_048_576:.2f} MiB JSON, "
          f"largest {largest / 1_048_576:.1f} MiB)")
    print(f"Upload plan: {len(plan['upload'])} new files, "
          f"{plan['uploadBytes'] / 2**30:.2f} GiB; {len(plan['reused'])} reused, "
          f"{plan['reusedBytes'] / 2**30:.2f} GiB; {plan['assetCount']} assets")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
