#!/usr/bin/env python3
"""Install the generated content a clone does not contain (ADR-0013).

    # after git clone (and `gh auth login` while the repository is private)
    python3 tools/fetch_assets.py --profile europe
    python3 tools/fetch_assets.py --list

Reads the pinned ``content/manifest.json`` (written by tools/publish_content.sh)
and ``content/profiles.toml``, downloads each pack from the GitHub release named
on the part (manifest version 3; older manifests fall back to the manifest-level
tag) with ``gh release download`` or plain HTTPS when the repository is public,
verifies the SHA-256 of every shard, the member list and the structures digest,
and installs into ``game/assets/terrain/``. Re-running with a newer manifest is
incremental: only shards whose SHA-256 changed are downloaded; removed shards
delete their members. ``--force`` reinstalls everything.
"""

from __future__ import annotations

import argparse
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fetch_terrain_bundle as fetch  # noqa: E402

DEFAULT_MANIFEST = ROOT / "content" / "manifest.json"
DEFAULT_PROFILES = ROOT / "content" / "profiles.toml"


def select(manifest: dict, patterns: list[str]) -> list[str]:
    """Manifest entry names for profile patterns (``kind:*`` or exact names/ids)."""
    names: list[str] = []
    for pattern in patterns:
        if pattern.endswith(":*"):
            kind = pattern[:-2]
            matches = [entry.get("name") or entry["id"]
                       for entry in manifest.get("bundles", [])
                       if entry.get("kind", "terrain") == kind]
        else:
            entry = fetch.find_entry(manifest, pattern)
            if entry is None:
                raise SystemExit(f"profile names '{pattern}', which is not in the manifest")
            matches = [entry.get("name") or entry["id"]]
        names.extend(name for name in matches if name not in names)
    return names


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--profile", default="")
    parser.add_argument("--bundle", action="append", default=[],
                        help="extra manifest id or name (repeatable)")
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    parser.add_argument("--profiles", type=Path, default=DEFAULT_PROFILES)
    parser.add_argument("--dest", type=Path, default=fetch.DEFAULT_DEST)
    parser.add_argument("--source-dir", type=Path, default=None,
                        help="install from local packs instead of downloading")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args(argv)

    if "://" not in args.manifest and not Path(args.manifest).exists():
        print(f"{args.manifest} does not exist: no content release is pinned yet "
              "(see docs/building.md)", file=sys.stderr)
        return 1
    manifest = fetch.load_manifest(args.manifest)
    profiles = tomllib.loads(args.profiles.read_text(encoding="utf-8"))["profiles"]
    if args.list:
        release = manifest.get("release", {})
        print(f"content {release.get('tag', '(local)')} from {release.get('repo', '-')}")
        for name, profile in profiles.items():
            bundles = select(manifest, profile.get("bundles", []))
            size = sum(fetch.find_entry(manifest, b)["bytes"] for b in bundles)
            print(f"  {name:10} {len(bundles):3} pack(s) {size / 1_073_741_824:6.2f} GiB  "
                  f"{profile.get('description', '')}")
        return 0
    if not args.profile and not args.bundle:
        print("use --profile <name>, --bundle <id> or --list", file=sys.stderr)
        return 1
    patterns = list(args.bundle)
    if args.profile:
        if args.profile not in profiles:
            print(f"unknown profile '{args.profile}' ({', '.join(profiles)})",
                  file=sys.stderr)
            return 1
        patterns = profiles[args.profile].get("bundles", []) + patterns
    names = select(manifest, patterns)
    # Terrain first, so a structures pack lands next to its terrain directory.
    names.sort(key=lambda name: fetch.find_entry(manifest, name).get("kind") == "structures")
    failures = 0
    for index, name in enumerate(names, start=1):
        print(f"[{index}/{len(names)}] {name}")
        failures += fetch.install(manifest, name, args.source_dir, args.dest, args.force)
    print(f"{len(names) - failures} installed or present, {failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
