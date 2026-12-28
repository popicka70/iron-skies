#!/usr/bin/env python3
"""Resolve local reference-library paths via IRON_SKIES_REFERENCE_DIR or <repo>/reference-photos."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV_VAR = "IRON_SKIES_REFERENCE_DIR"
PREFIX = "reference-photos"


def reference_dir(root: Path = ROOT) -> Path:
    """Return the active reference root: $IRON_SKIES_REFERENCE_DIR if set, else <root>/reference-photos."""
    override = os.environ.get(ENV_VAR, "").strip()
    if override:
        return Path(override).expanduser()
    return root / PREFIX


def resolve_reference_path(raw: str | Path, root: Path = ROOT) -> Path:
    """Resolve a repo-relative path, routing `reference-photos/...` through IRON_SKIES_REFERENCE_DIR.

    Non-reference paths (such as `build/blueprint-src/...`) stay anchored at `root`.
    If a resolved reference file is missing by exact case, falls back to its lowercase
    filename in the same directory when present.
    """
    path = Path(raw)
    if path.is_absolute():
        return path

    posix = path.as_posix()
    if posix == PREFIX:
        return reference_dir(root)
    if posix.startswith(f"{PREFIX}/"):
        rel = posix[len(PREFIX) + 1 :]
        candidate = reference_dir(root) / rel
        if not candidate.exists():
            lowered = candidate.with_name(candidate.name.lower())
            if lowered.exists():
                return lowered
        return candidate

    return root / path
