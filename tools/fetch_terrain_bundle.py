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


def entry_parts(entry: dict) -> list[dict]:
    """Archive parts of a manifest entry (version 2 ``parts`` or version 1 ``file``)."""
    if entry.get("parts"):
        return entry["parts"]
    return [{"file": entry["file"], "sha256": entry.get("sha256"),
             "url": entry.get("url", "")}]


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
        url = part.get("url") or (urllib.parse.urljoin(
            manifest["baseUrl"].rstrip("/") + "/", name) if manifest.get("baseUrl") else "")
        if release.get("repo") and release.get("tag") and shutil.which("gh"):
            print(f"downloading {name} from {release['repo']} {release['tag']}")
            gh_download(release["repo"], release["tag"], name, archive)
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


def install_structures(entry: dict, archives: list[Path], dest: Path, force: bool) -> int:
    """Install ``structures-<id>.tar.xz`` next to, never over, the id's terrain."""
    region = entry["id"]
    target = dest / region / "structures"
    if target.exists() and not force:
        print(f"{region} structures already installed at {target} (use --force)")
        return 0
    expected_digest = entry.get("digest")
    if not expected_digest:
        print(f"manifest entry for {region} has no structures digest", file=sys.stderr)
        return 1

    temp = Path(tempfile.mkdtemp(prefix=f".{region}-structures-", dir=dest))
    try:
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
        (target / ".installed.json").write_text(
            json.dumps({
                "kind": "structures",
                "id": region,
                "sha256": [part.get("sha256") for part in entry_parts(entry)],
                "digest": actual_digest,
                "installed": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }, indent=2) + "\n",
            encoding="utf-8")
    finally:
        if temp.exists():
            shutil.rmtree(temp, ignore_errors=True)

    print(f"installed structures {region} -> {target} (digest verified)")
    return 0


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
    target = dest / entry["id"]
    already = target / "structures" if kind == "structures" else target
    if already.exists() and not force:
        if kind == "structures":
            print(f"{entry['id']} structures already installed at {already} "
                  f"(use --force)")
        else:
            print(f"{entry['id']} already installed at {already} (use --force)")
        return 0

    archives: list[Path] = []
    try:
        for part in entry_parts(entry):
            archives.append(fetch_part(manifest, part, source_dir, dest))
        if kind == "structures":
            return install_structures(entry, archives, dest, force)
        return install_terrain(entry, archives, dest)
    except RuntimeError as error:
        print(str(error), file=sys.stderr)
        return 1
    finally:
        if source_dir is None:
            for archive in archives:
                archive.unlink(missing_ok=True)


def install_terrain(entry: dict, archives: list[Path], dest: Path) -> int:
    bundle_id = entry["id"]
    actual = [part.get("sha256") for part in entry_parts(entry)]
    target = dest / bundle_id
    temp = Path(tempfile.mkdtemp(prefix=f".{bundle_id}-", dir=dest))
    try:
        for archive in archives:
            print(f"extracting {archive.name} ...")
            safe_extract(archive, temp)
        # Structures of the same id live inside the terrain directory; keep them.
        kept = target / "structures"
        if kept.is_dir() and not (temp / "structures").exists():
            kept.rename(temp / "structures")
        if target.exists():
            shutil.rmtree(target)
        temp.rename(target)
        (target / ".installed.json").write_text(
            json.dumps({
                "id": bundle_id,
                "sha256": actual,
                "installed": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }, indent=2) + "\n",
            encoding="utf-8")
    finally:
        if temp.exists():
            shutil.rmtree(temp, ignore_errors=True)

    print(f"installed {bundle_id} -> {target}")
    return 0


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
                  f"{len(entry_parts(entry))} part(s)")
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
