#!/usr/bin/env python3
"""Download, verify and install an optional terrain bundle.

The installer/first-run helper calls this after reading the manifest written by
`package_terrain.py`. It supports HTTP(S) and a local package directory, verifies
the SHA-256, extracts safely, and leaves the bundle in the runtime directory.

    # list options
    python3 tools/fetch_terrain_bundle.py \
        --manifest build/terrain/manifest.json --list

    # install from a local package directory (installer / offline use)
    python3 tools/fetch_terrain_bundle.py \
        --manifest build/terrain/manifest.json \
        --bundle normandy-1944 --source-dir build/terrain

    # install from the manifest URL
    python3 tools/fetch_terrain_bundle.py \
        --manifest https://example.invalid/iron-skies/terrain/manifest.json \
        --bundle europe-500m-1944

Manifest version 3 records a ``tag`` per part, so a pack can mix unchanged parts
from an older release with newly uploaded shards. Re-running against a newer
manifest is incremental: ``.installed.json`` records the installed shards, their
SHA-256 and member files; unchanged shards are skipped, changed shards replace
their old members, and removed shards delete theirs. ``--force`` reinstalls
everything.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import subprocess
import tarfile
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DEST = ROOT / "game" / "assets" / "terrain"
USER_AGENT = "IronSkies/0.1 (terrain installer)"
TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))


def load_manifest(path: str) -> dict:
    if "://" in path:
        request = urllib.request.Request(path, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.loads(response.read())
    return json.loads(Path(path).read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def members_sha256(members: list[str]) -> str:
    """Must match ``package_terrain.members_sha256``."""
    return hashlib.sha256("\n".join(sorted(members)).encode("utf-8")).hexdigest()


def download(url: str, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            request = urllib.request.Request(
                url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=600) as response:
                with destination.open("wb") as handle:
                    shutil.copyfileobj(response, handle)
            return
        except Exception as error:  # noqa: BLE001 - retry transient downloads
            last_error = error
            print(f"  download failed ({error}); retry {attempt + 1}/3",
                  file=sys.stderr)
            time.sleep(5.0 + attempt * 5.0)
    raise RuntimeError(f"download failed: {last_error}")


def safe_extract(archive: Path, destination: Path) -> None:
    """Extract a ``.tar`` or ``.tar.xz`` after rejecting absolute/parent paths and links."""
    destination.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r:*") as tar:
        for member in tar.getmembers():
            name = PurePosixPath(member.name)
            if name.is_absolute() or ".." in name.parts:
                raise RuntimeError(f"unsafe archive member: {member.name}")
            if not (member.isfile() or member.isdir()):
                raise RuntimeError(f"unsupported archive member type: {member.name}")
        tar.extractall(destination, filter="data")


def archive_members(archive: Path) -> list[str]:
    """File members of an archive, in archive order."""
    with tarfile.open(archive, "r:*") as tar:
        return [member.name for member in tar.getmembers() if member.isfile()]


def entry_parts(entry: dict) -> list[dict]:
    """Archive parts of a manifest entry (version 3/2 ``parts`` or version 1 ``file``)."""
    if entry.get("parts"):
        return entry["parts"]
    return [{"file": entry["file"], "sha256": entry.get("sha256"),
             "bytes": entry.get("bytes"), "url": entry.get("url", "")}]


def part_tag(manifest: dict, part: dict) -> str:
    """Release tag holding this part (version 3); falls back to the manifest tag."""
    return part.get("tag") or (manifest.get("release") or {}).get("tag", "")


def gh_download(repo: str, tag: str, file: str, destination: Path) -> None:
    """Download one release asset with the GitHub CLI (works for private repos)."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    command = ["gh", "release", "download", tag, "--repo", repo,
               "--pattern", file, "--output", str(destination), "--clobber"]
    result = subprocess.run(command, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"gh release download failed for {file} "
                           f"(is `gh auth login` done?)")


def fetch_part(manifest: dict, part: dict, source_dir: Path | None,
               scratch: Path) -> Path:
    """Local path of a verified part: from ``source_dir``, ``gh`` or HTTPS."""
    name = part["file"]
    if source_dir is not None:
        archive = source_dir / name
        if not archive.exists():
            raise RuntimeError(f"archive missing: {archive}")
    else:
        archive = scratch / f".{name}.part"
        release = manifest.get("release") or {}
        tag = part_tag(manifest, part)
        url = part.get("url") or (urllib.parse.urljoin(
            manifest["baseUrl"].rstrip("/") + "/", name) if manifest.get("baseUrl") else "")
        if release.get("repo") and tag and shutil.which("gh"):
            print(f"downloading {name} from {release['repo']} {tag}")
            gh_download(release["repo"], tag, name, archive)
        elif url:
            print(f"downloading {url}")
            download(url, archive)
        else:
            raise RuntimeError(f"no download source for {name}")
    actual = sha256(archive)
    if actual != part.get("sha256"):
        if source_dir is None:
            archive.unlink(missing_ok=True)
        raise RuntimeError(f"checksum mismatch for {name}: {actual}")
    return archive


def verify_part_members(archive: Path, part: dict) -> list[str]:
    """Return the logical installed members and check the manifest record."""
    names = archive_members(archive)
    recreate = [name for name in part.get("recreate", []) if name not in names]
    logical = sorted(names + recreate)
    if "members" in part and len(logical) != int(part["members"]):
        raise RuntimeError(
            f"{part['file']}: {len(logical)} members != manifest {part['members']}")
    if "membersSha256" in part and members_sha256(logical) != part["membersSha256"]:
        raise RuntimeError(f"{part['file']}: member list hash mismatch")
    return logical


def member_path(root: Path, relative: str) -> Path:
    """``root / relative`` for a manifest/install-state member, refusing anything that
    could leave ``root`` (absolute paths, ``..`` parts, empty names). Members come from
    the manifest and ``.installed.json``, so they are checked like archive members."""
    name = PurePosixPath(relative)
    if not relative or name.is_absolute() or ".." in name.parts or "\\" in relative:
        raise RuntimeError(f"unsafe member path: {relative!r}")
    path = root / name
    if not path.resolve().is_relative_to(root.resolve()):
        raise RuntimeError(f"member path leaves {root}: {relative!r}")
    return path


def recreate_members(root: Path, part: dict) -> None:
    """Re-create ``*.jpg.bin`` files the packager de-duplicated against ``*.jpg``."""
    for relative in part.get("recreate", []):
        if not relative.endswith(".jpg.bin"):
            raise RuntimeError(f"unexpected recreate member: {relative!r}")
        destination = member_path(root, relative)
        source = member_path(root, relative[:-4])  # strip ".bin"
        if not source.is_file():
            raise RuntimeError(f"cannot recreate {relative}: {source} is missing")
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)


def remove_members(root: Path, members) -> None:
    for relative in members or []:
        path = member_path(root, relative)
        try:
            path.unlink()
        except FileNotFoundError:
            continue


def load_installed(target: Path) -> dict | None:
    path = target / ".installed.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def installed_shards(target: Path) -> dict | None:
    data = load_installed(target)
    shards = data.get("shards") if data else None
    return shards if isinstance(shards, dict) else None


def shard_record(manifest: dict, part: dict, members: list[str]) -> dict:
    return {
        "sha256": part.get("sha256"),
        "tag": part_tag(manifest, part),
        "bytes": part.get("bytes"),
        "members": members,
    }


def write_installed(target: Path, data: dict) -> None:
    data["installed"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    (target / ".installed.json").write_text(
        json.dumps(data, indent=2) + "\n", encoding="utf-8")


def entry_names(entry: dict) -> set[str]:
    names = {entry.get("id"), entry.get("name"), entry.get("file")}
    file = entry.get("file")
    if file and file.endswith(".tar.xz"):
        names.add(file[:-len(".tar.xz")])
    names.discard(None)
    return names


def find_entry(manifest: dict, bundle_id: str) -> dict | None:
    return next(
        (item for item in manifest.get("bundles", [])
         if bundle_id in entry_names(item)),
        None,
    )


def _fetch(manifest: dict, part: dict, source_dir: Path | None, scratch: Path) -> Path:
    return fetch_part(manifest, part, source_dir, scratch)


def install_structures_full(entry: dict, manifest: dict, source_dir: Path | None,
                            dest: Path) -> int:
    region = entry["id"]
    target = dest / region / "structures"
    expected_digest = entry.get("digest")
    if not expected_digest:
        print(f"manifest entry for {region} has no structures digest", file=sys.stderr)
        return 1

    temp = Path(tempfile.mkdtemp(prefix=f".{region}-structures-", dir=dest))
    archives: list[Path] = []
    members: dict[str, list[str]] = {}
    try:
        for part in entry_parts(entry):
            archive = _fetch(manifest, part, source_dir, dest)
            archives.append(archive)
            members[part["file"]] = verify_part_members(archive, part)
        for archive in archives:
            print(f"extracting {archive.name} ...")
            safe_extract(archive, temp)
        source = temp / region / "structures"
        if not source.is_dir():
            print(f"archive has no {region}/structures/ directory", file=sys.stderr)
            return 1
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            shutil.rmtree(target)
        source.rename(target)

        import check_structures

        manifest_path = target / "manifest.json"
        if not manifest_path.is_file():
            shutil.rmtree(target, ignore_errors=True)
            print(f"installed bundle has no {manifest_path}", file=sys.stderr)
            return 1
        actual_digest, _lines = check_structures.digest(manifest_path)
        if actual_digest != expected_digest:
            shutil.rmtree(target, ignore_errors=True)
            print(f"bundle digest mismatch for {region}: {actual_digest}",
                  file=sys.stderr)
            return 1
        shards = {
            part["file"]: shard_record(manifest, part, members[part["file"]])
            for part in entry_parts(entry)
        }
        write_installed(target, {
            "version": 3, "kind": "structures", "id": region,
            "digest": actual_digest, "shards": shards,
        })
    finally:
        if temp.exists():
            shutil.rmtree(temp, ignore_errors=True)
        if source_dir is None:
            for archive in archives:
                archive.unlink(missing_ok=True)

    print(f"installed structures {region} -> {target} (digest verified)")
    return 0


def install_structures_incremental(entry: dict, manifest: dict,
                                   source_dir: Path | None, dest: Path) -> int:
    region = entry["id"]
    target = dest / region / "structures"
    expected_digest = entry.get("digest")
    if not expected_digest:
        print(f"manifest entry for {region} has no structures digest", file=sys.stderr)
        return 1
    old = installed_shards(target) or {}
    parts = entry_parts(entry)
    new_names = {part["file"] for part in parts}
    for name in old:
        if name not in new_names:
            print(f"removing shard {name}")
            remove_members(dest, old[name].get("members"))
    shards = {}
    for part in parts:
        name = part["file"]
        previous = old.get(name)
        if previous and previous.get("sha256") == part.get("sha256"):
            shards[name] = previous
            continue
        archive = _fetch(manifest, part, source_dir, dest)
        try:
            logical = verify_part_members(archive, part)
            if previous:
                stale = set(previous.get("members", [])) - set(logical)
                remove_members(dest, stale)
            print(f"extracting {archive.name} ...")
            safe_extract(archive, dest)
            recreate_members(dest, part)
            shards[name] = shard_record(manifest, part, logical)
        finally:
            if source_dir is None:
                archive.unlink(missing_ok=True)

    import check_structures

    manifest_path = target / "manifest.json"
    if not manifest_path.is_file():
        print(f"installed bundle has no {manifest_path}", file=sys.stderr)
        return 1
    actual_digest, _lines = check_structures.digest(manifest_path)
    if actual_digest != expected_digest:
        print(f"bundle digest mismatch for {region}: {actual_digest}", file=sys.stderr)
        return 1
    write_installed(target, {
        "version": 3, "kind": "structures", "id": region,
        "digest": actual_digest, "shards": shards,
    })
    print(f"updated structures {region} -> {target} (digest verified)")
    return 0


def install_terrain_full(entry: dict, manifest: dict, source_dir: Path | None,
                         dest: Path) -> int:
    bundle_id = entry["id"]
    target = dest / bundle_id
    temp = Path(tempfile.mkdtemp(prefix=f".{bundle_id}-", dir=dest))
    archives: list[Path] = []
    members: dict[str, list[str]] = {}
    try:
        for part in entry_parts(entry):
            archive = _fetch(manifest, part, source_dir, dest)
            archives.append(archive)
            members[part["file"]] = verify_part_members(archive, part)
        for archive, part in zip(archives, entry_parts(entry)):
            print(f"extracting {archive.name} ...")
            safe_extract(archive, temp)
            recreate_members(temp, part)
        # Structures of the same id live inside the terrain directory; keep them.
        kept = target / "structures"
        if kept.is_dir() and not (temp / "structures").exists():
            kept.rename(temp / "structures")
        if target.exists():
            shutil.rmtree(target)
        temp.rename(target)
        shards = {
            part["file"]: shard_record(manifest, part, members[part["file"]])
            for part in entry_parts(entry)
        }
        write_installed(target, {
            "version": 3, "kind": "terrain", "id": bundle_id, "shards": shards,
        })
    finally:
        if temp.exists():
            shutil.rmtree(temp, ignore_errors=True)
        if source_dir is None:
            for archive in archives:
                archive.unlink(missing_ok=True)

    print(f"installed {bundle_id} -> {target}")
    return 0


def install_terrain_incremental(entry: dict, manifest: dict,
                                source_dir: Path | None, dest: Path) -> int:
    bundle_id = entry["id"]
    target = dest / bundle_id
    old = installed_shards(target) or {}
    parts = entry_parts(entry)
    new_names = {part["file"] for part in parts}
    for name in old:
        if name not in new_names:
            print(f"removing shard {name}")
            remove_members(target, old[name].get("members"))
    shards = {}
    for part in parts:
        name = part["file"]
        previous = old.get(name)
        if previous and previous.get("sha256") == part.get("sha256"):
            shards[name] = previous
            continue
        archive = _fetch(manifest, part, source_dir, dest)
        try:
            logical = verify_part_members(archive, part)
            if previous:
                stale = set(previous.get("members", [])) - set(logical)
                remove_members(target, stale)
            print(f"extracting {archive.name} ...")
            safe_extract(archive, target)
            recreate_members(target, part)
            shards[name] = shard_record(manifest, part, logical)
        finally:
            if source_dir is None:
                archive.unlink(missing_ok=True)
    write_installed(target, {
        "version": 3, "kind": "terrain", "id": bundle_id, "shards": shards,
    })
    print(f"updated {bundle_id} -> {target}")
    return 0


def install_structures(entry: dict, manifest: dict, source_dir: Path | None,
                       dest: Path, force: bool) -> int:
    """Install ``structures-<id>`` next to, never over, the id's terrain."""
    region = entry["id"]
    target = dest / region / "structures"
    if target.exists() and not force:
        if installed_shards(target) is None:
            print(f"{region} structures already installed at {target} (use --force)")
            return 0
        return install_structures_incremental(entry, manifest, source_dir, dest)
    return install_structures_full(entry, manifest, source_dir, dest)


def install_terrain(entry: dict, manifest: dict, source_dir: Path | None,
                    dest: Path, force: bool) -> int:
    bundle_id = entry["id"]
    target = dest / bundle_id
    if target.exists() and not force:
        if installed_shards(target) is None:
            print(f"{bundle_id} already installed at {target} (use --force)")
            return 0
        return install_terrain_incremental(entry, manifest, source_dir, dest)
    return install_terrain_full(entry, manifest, source_dir, dest)


def install(
    manifest: dict, bundle_id: str, source_dir: Path | None,
    dest: Path, force: bool,
) -> int:
    entry = find_entry(manifest, bundle_id)
    if entry is None:
        print(f"bundle '{bundle_id}' not in manifest", file=sys.stderr)
        return 1

    dest.mkdir(parents=True, exist_ok=True)
    kind = entry.get("kind", "terrain")
    try:
        if kind == "structures":
            return install_structures(entry, manifest, source_dir, dest, force)
        return install_terrain(entry, manifest, source_dir, dest, force)
    except RuntimeError as error:
        print(str(error), file=sys.stderr)
        return 1


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--bundle", action="append", default=[])
    parser.add_argument("--dest", type=Path, default=DEFAULT_DEST)
    parser.add_argument("--source-dir", type=Path, default=None)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args(argv)

    manifest = load_manifest(args.manifest)
    bundles = manifest.get("bundles", [])
    if args.list:
        for entry in bundles:
            kind = entry.get("kind", "terrain")
            label = entry.get("name") or entry["id"]
            print(f"{kind:10} {label:28} "
                  f"{entry['bytes'] / 1_048_576:8.1f} MiB  "
                  f"{len(entry_parts(entry))} shard(s)")
        return 0

    if not args.bundle:
        print("use --bundle <id> (or --list)", file=sys.stderr)
        return 1
    failures = 0
    for bundle_id in args.bundle:
        failures += install(
            manifest, bundle_id, args.source_dir, args.dest, args.force)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
