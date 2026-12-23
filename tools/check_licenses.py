#!/usr/bin/env python3
"""Fail if any binary asset under game/assets is not registered.

An asset is registered when either:
  * a sidecar licence exists next to it  (e.g. ``spitfire.glb.LICENSE``), or
  * a ``LICENSE``/``.LICENSE`` file exists in an ancestor directory, or
  * its repository-relative path appears in docs/assets-and-licensing.md.

It also enforces ADR-0015 (open code, protected assets): LICENSE-ASSETS.md must
exist, and no licence file for project-original assets (under game/assets, art,
tools/blender, tools/textures — third-party art/reference-models excepted) may
declare plain CC BY 4.0. CC BY-SA files are the recorded share-alike exceptions.

Run from the repository root: python3 tools/check_licenses.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "game" / "assets"
REGISTER = ROOT / "docs" / "assets-and-licensing.md"

ASSET_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".webp", ".tga", ".dds", ".ktx2", ".exr", ".hdr",
    ".glb", ".gltf", ".fbx", ".blend", ".obj",
    ".r16", ".bin",
    ".wav", ".ogg", ".flac", ".mp3",
    ".ttf", ".otf",
}

DIR_LICENCE_NAMES = ("LICENSE", ".LICENSE", "LICENSE-DATA.txt")


def _iter_git_files(root: Path, subdirs: tuple[str, ...]) -> list[Path] | None:
    """Return tracked and non-git-ignored files under ``subdirs`` via ``git ls-files``.

    Returns ``None`` when ``root`` is not a git checkout (e.g. temp dirs in unit
    tests or release tarballs), allowing callers to fall back to ``os.walk``.
    """
    if not (root / ".git").exists():
        return None
    try:
        out = subprocess.check_output(
            [
                "git", "-C", str(root), "ls-files", "-z",
                "--cached", "--others", "--exclude-standard", "--", *subdirs,
            ],
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    files: list[Path] = []
    for raw in out.split(b"\x00"):
        if not raw:
            continue
        path = root / raw.decode("utf-8", errors="surrogateescape")
        if path.is_file():
            files.append(path)
    return files


def _dir_has_licence(directory: Path, cache: dict[Path, bool], assets_root: Path) -> bool:
    cur = directory
    chain: list[Path] = []
    while cur >= assets_root:
        cached = cache.get(cur)
        if cached is not None:
            for item in chain:
                cache[item] = cached
            return cached
        chain.append(cur)
        if any((cur / name).exists() for name in DIR_LICENCE_NAMES):
            for item in chain:
                cache[item] = True
            return True
        if cur == assets_root:
            break
        cur = cur.parent
    for item in chain:
        cache[item] = False
    return False


def is_registered(
    path: Path,
    register_text: str,
    root: Path = ROOT,
    assets_root: Path = ASSETS,
    dir_cache: dict[Path, bool] | None = None,
) -> bool:
    if path.with_name(path.name + ".LICENSE").exists():
        return True
    if path.with_name(path.name + ".license").exists():
        return True

    if dir_cache is not None:
        if _dir_has_licence(path.parent, dir_cache, assets_root):
            return True
    else:
        directory = path.parent
        while directory >= assets_root:
            if any((directory / name).exists() for name in DIR_LICENCE_NAMES):
                return True
            if directory == assets_root:
                break
            directory = directory.parent

    rel = path.relative_to(root).as_posix()
    return rel in register_text


ASSET_LICENCE = ROOT / "LICENSE-ASSETS.md"
OWN_LICENCE_ROOTS = ("game/assets", "art", "tools/blender", "tools/textures")
THIRD_PARTY_ROOTS = ("art/reference-models",)
LICENCE_NAMES = {"LICENSE", ".LICENSE", "LICENSE.txt", "LICENSE.md"}


def declares_plain_cc_by(text: str) -> bool:
    """True when a licence text grants CC BY 4.0 without share-alike (ADR-0015 forbids it)."""
    lowered = text.lower()
    plain = ("attribution 4.0 international" in lowered
             or "licensed under cc by 4.0" in lowered
             or "licence: cc by 4.0" in lowered
             or ", cc by 4.0." in lowered)
    return plain and "sharealike" not in lowered and "share-alike" not in lowered


def own_licence_violations(root: Path = ROOT) -> list[str]:
    """Licence files of project-original assets that still declare plain CC BY 4.0."""
    bad = []
    git_files = _iter_git_files(root, OWN_LICENCE_ROOTS)
    if git_files is not None:
        candidates = sorted(p for p in git_files if p.name in LICENCE_NAMES)
    else:
        candidates = []
        for base in OWN_LICENCE_ROOTS:
            top = root / base
            if not top.exists():
                continue
            for dirpath, dirnames, filenames in os.walk(top):
                dirnames.sort()
                d = Path(dirpath)
                rel_dir = d.relative_to(root).as_posix()
                if any(rel_dir == t or rel_dir.startswith(t + "/") for t in THIRD_PARTY_ROOTS):
                    dirnames.clear()
                    continue
                for fname in sorted(filenames):
                    if fname in LICENCE_NAMES:
                        candidates.append(d / fname)

    for path in candidates:
        rel = path.relative_to(root).as_posix()
        if any(rel.startswith(t + "/") for t in THIRD_PARTY_ROOTS):
            continue
        if declares_plain_cc_by(path.read_text(encoding="utf-8", errors="replace")):
            bad.append(rel)
    return bad


PHOTO_REFERENCES = ROOT / "data" / "photoreal" / "references.json"
PHOTO_SHEETS = "docs/media/photoreal-review"
PHOTO_FIELDS = ("id", "view", "title", "author", "licence", "sourceUrl", "imageUrl",
                "estimatedHeightM", "estimatedSunElevationDeg")
PHOTO_LICENCES = ("cc0", "public domain", "cc by ", "cc by-sa ")


def reference_photo_violations(root: Path = ROOT, register_text: str | None = None) -> list[str]:
    """Reference photographs without a full source, and committed review sheets that are not registered.

    Share-alike photographs may be listed, but a sheet credits only what it shows: the register names
    each sheet with the authors and licences of the photographs in it.
    """
    path = root / PHOTO_REFERENCES.relative_to(ROOT)
    if register_text is None:
        register = root / REGISTER.relative_to(ROOT)
        register_text = register.read_text(encoding="utf-8") if register.exists() else ""
    bad = []
    if path.exists():
        for ref in json.loads(path.read_text(encoding="utf-8"))["references"]:
            name = ref.get("id", "?")
            missing = [f for f in PHOTO_FIELDS if ref.get(f) in (None, "")]
            if missing:
                bad.append(f"reference photograph {name}: missing {', '.join(missing)}")
            if not str(ref.get("licence", "")).lower().startswith(PHOTO_LICENCES):
                bad.append(f"reference photograph {name}: licence '{ref.get('licence')}' is not open")
    sheets = root / PHOTO_SHEETS
    if sheets.exists():
        for sheet in sorted(p for p in sheets.iterdir() if p.suffix.lower() in ASSET_EXTENSIONS):
            rel = sheet.relative_to(root).as_posix()
            if rel not in register_text:
                bad.append(f"{rel}: not in docs/assets-and-licensing.md")
    return bad


def main() -> int:
    if not ASSETS.exists():
        print("No game/assets directory yet — nothing to check.")
        return 0

    register_text = REGISTER.read_text(encoding="utf-8") if REGISTER.exists() else ""
    unregistered = []
    dir_cache: dict[Path, bool] = {}

    asset_files = _iter_git_files(ROOT, ("game/assets",))
    if asset_files is not None:
        candidates = sorted(
            p for p in asset_files if p.suffix.lower() in ASSET_EXTENSIONS
        )
    else:
        candidates = []
        for dirpath, dirnames, filenames in os.walk(ASSETS):
            dirnames.sort()
            d = Path(dirpath)
            if _dir_has_licence(d, dir_cache, ASSETS):
                # Ancestor directory carries a covering licence; skip subtree.
                dirnames.clear()
                continue
            for fname in sorted(filenames):
                p = d / fname
                if p.suffix.lower() in ASSET_EXTENSIONS:
                    candidates.append(p)

    for path in candidates:
        if not is_registered(path, register_text, dir_cache=dir_cache):
            unregistered.append(path.relative_to(ROOT).as_posix())

    failed = False
    if unregistered:
        print("Unregistered assets (add a sidecar .LICENSE or a register entry):")
        for item in unregistered:
            print(f"  - {item}")
        failed = True

    if not ASSET_LICENCE.exists():
        print("LICENSE-ASSETS.md is missing (ADR-0015).")
        failed = True
    violations = own_licence_violations()
    if violations:
        print("Project asset licence files declare CC BY 4.0 (ADR-0015: protected assets):")
        for item in violations:
            print(f"  - {item}")
        failed = True
    photos = reference_photo_violations(register_text=register_text)
    if photos:
        print("Reference photographs (spec 0074):")
        for item in photos:
            print(f"  - {item}")
        failed = True
    if failed:
        return 1

    print("All assets are registered.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
