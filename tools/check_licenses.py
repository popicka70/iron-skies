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


def is_registered(path: Path, register_text: str) -> bool:
    if path.with_name(path.name + ".LICENSE").exists():
        return True
    if path.with_name(path.name + ".license").exists():
        return True

    directory = path.parent
    while directory >= ASSETS:
        if ((directory / "LICENSE").exists() or (directory / ".LICENSE").exists()
                or (directory / "LICENSE-DATA.txt").exists()):
            return True
        if directory == ASSETS:
            break
        directory = directory.parent

    rel = path.relative_to(ROOT).as_posix()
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
    for base in OWN_LICENCE_ROOTS:
        top = root / base
        if not top.exists():
            continue
        for path in sorted(top.rglob("*")):
            if not path.is_file() or path.name not in LICENCE_NAMES:
                continue
            rel = path.relative_to(root).as_posix()
            if any(rel.startswith(t + "/") for t in THIRD_PARTY_ROOTS):
                continue
            if declares_plain_cc_by(path.read_text(encoding="utf-8", errors="replace")):
                bad.append(rel)
    return bad


def main() -> int:
    if not ASSETS.exists():
        print("No game/assets directory yet — nothing to check.")
        return 0

    register_text = REGISTER.read_text(encoding="utf-8") if REGISTER.exists() else ""
    unregistered = []

    for path in sorted(ASSETS.rglob("*")):
        if not path.is_file():
            continue
        if path.suffix.lower() not in ASSET_EXTENSIONS:
            continue
        if not is_registered(path, register_text):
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
    if failed:
        return 1

    print("All assets are registered.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
