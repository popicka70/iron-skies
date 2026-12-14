#!/usr/bin/env python3
"""Enforce the 1,200-line file-size cap and ratchet baseline for C# and Python files.

Scope:
  * C#: src/, game/scripts/, tests/IronSkies.FlightModel.Tests/ (*.cs)
  * Python: tools/, tests/python/ (*.py), excluding single-asset Blender scripts
    matching tools/blender/**/build_*.py.

Any file over MAX_LINES (1,200) must appear in tools/file_size_baseline.json and
may never exceed its recorded baseline line count. Refactored or deleted files
must be pruned from the baseline via --prune-baseline.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BASELINE = ROOT / "tools" / "file_size_baseline.json"
MAX_LINES = 1200

CS_ROOTS = ("src", "game/scripts", "tests/IronSkies.FlightModel.Tests")
PY_ROOTS = ("tools", "tests/python")
IGNORED_DIR_NAMES = {"bin", "obj", ".godot", "__pycache__"}


@dataclass(frozen=True)
class SizeViolation:
    path: str
    kind: str
    detail: str


def _is_ignored_parts(rel_parts: tuple[str, ...]) -> bool:
    return any(part in IGNORED_DIR_NAMES for part in rel_parts)


def _is_excluded_blender_script(rel_posix: str) -> bool:
    if not rel_posix.startswith("tools/blender/"):
        return False
    return Path(rel_posix).name.startswith("build_")


def _iter_git_files(root: Path, subdirs: tuple[str, ...]) -> list[Path] | None:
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


def _iter_walk_files(root: Path, subdirs: tuple[str, ...]) -> list[Path]:
    files: list[Path] = []
    for subdir in subdirs:
        base = root / subdir
        if not base.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIR_NAMES)
            for filename in sorted(filenames):
                files.append(Path(dirpath) / filename)
    return files


def collect_target_files(root: Path) -> list[tuple[str, Path]]:
    """Return sorted (repo-relative-posix, Path) pairs for all in-scope C# and Python files."""
    candidates = _iter_git_files(root, CS_ROOTS + PY_ROOTS)
    if candidates is None:
        candidates = _iter_walk_files(root, CS_ROOTS + PY_ROOTS)

    targets: dict[str, Path] = {}
    for path in candidates:
        try:
            rel = path.relative_to(root)
        except ValueError:
            continue
        rel_posix = rel.as_posix()
        if _is_ignored_parts(rel.parts):
            continue
        if path.suffix == ".cs" and any(rel_posix.startswith(r + "/") for r in CS_ROOTS):
            targets[rel_posix] = path
        elif path.suffix == ".py" and any(rel_posix.startswith(r + "/") for r in PY_ROOTS):
            if _is_excluded_blender_script(rel_posix):
                continue
            targets[rel_posix] = path

    return sorted(targets.items(), key=lambda item: item[0])


def count_lines(path: Path) -> int:
    return len(path.read_text(encoding="utf-8", errors="replace").splitlines())


def scan_line_counts(root: Path) -> dict[str, int]:
    return {rel: count_lines(path) for rel, path in collect_target_files(root)}


def load_baseline(baseline_path: Path) -> dict[str, int]:
    if not baseline_path.is_file():
        return {}
    data = json.loads(baseline_path.read_text(encoding="utf-8"))
    raw_files = data.get("files")
    if not isinstance(raw_files, dict):
        raise ValueError(f"Invalid baseline format in {baseline_path}: 'files' must be an object")
    out: dict[str, int] = {}
    for key, val in raw_files.items():
        if not isinstance(key, str) or not isinstance(val, int) or isinstance(val, bool):
            raise ValueError(f"Invalid baseline entry {key!r}: {val!r}")
        out[key] = val
    return out


def save_baseline(baseline_path: Path, files: dict[str, int], max_lines: int = MAX_LINES) -> None:
    payload = {
        "max_lines": max_lines,
        "files": {k: files[k] for k in sorted(files)},
    }
    baseline_path.parent.mkdir(parents=True, exist_ok=True)
    baseline_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def check_file_sizes(
    root: Path,
    baseline_path: Path,
    max_lines: int = MAX_LINES,
) -> tuple[list[SizeViolation], int]:
    counts = scan_line_counts(root)
    if not baseline_path.is_file():
        return (
            [SizeViolation(baseline_path.as_posix(), "missing-baseline", "baseline file missing")],
            len(counts),
        )

    baseline = load_baseline(baseline_path)
    violations: list[SizeViolation] = []

    for rel, lines in counts.items():
        if rel in baseline:
            allowed = baseline[rel]
            if allowed <= max_lines:
                continue  # reported in baseline audit loop below
            if lines > allowed:
                violations.append(
                    SizeViolation(
                        rel,
                        "ratchet-growth",
                        f"{lines} > baseline {allowed} (+{lines - allowed} lines)",
                    )
                )
        elif lines > max_lines:
            violations.append(
                SizeViolation(
                    rel,
                    "exceeds-cap",
                    f"{lines} > {max_lines} line cap",
                )
            )

    for rel, allowed in sorted(baseline.items()):
        if allowed <= max_lines:
            violations.append(
                SizeViolation(
                    rel,
                    "invalid-baseline",
                    f"baseline {allowed} <= {max_lines}; run --prune-baseline",
                )
            )
            continue
        if rel not in counts:
            violations.append(
                SizeViolation(
                    rel,
                    "stale-baseline",
                    "file missing or excluded; run --prune-baseline",
                )
            )
            continue
        if counts[rel] <= max_lines:
            violations.append(
                SizeViolation(
                    rel,
                    "stale-baseline",
                    f"{counts[rel]} <= {max_lines}; run --prune-baseline",
                )
            )

    return violations, len(counts)


def prune_baseline(
    root: Path,
    baseline_path: Path,
    max_lines: int = MAX_LINES,
) -> dict[str, int]:
    counts = scan_line_counts(root)
    existing = load_baseline(baseline_path)
    pruned: dict[str, int] = {}
    for rel, allowed in existing.items():
        current = counts.get(rel)
        if current is None or current <= max_lines:
            continue
        # Never raise an existing baseline limit; only keep or lower it.
        pruned[rel] = min(allowed, current)
    save_baseline(baseline_path, pruned, max_lines=max_lines)
    return pruned


def init_baseline(
    root: Path,
    baseline_path: Path,
    max_lines: int = MAX_LINES,
) -> dict[str, int]:
    counts = scan_line_counts(root)
    initial = {rel: lines for rel, lines in counts.items() if lines > max_lines}
    save_baseline(baseline_path, initial, max_lines=max_lines)
    return initial


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--root",
        type=Path,
        default=ROOT,
        help="Repository root (default: parent of tools/)",
    )
    parser.add_argument(
        "--baseline",
        type=Path,
        default=None,
        help="Baseline JSON path (default: <root>/tools/file_size_baseline.json)",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--prune-baseline",
        action="store_true",
        help="Remove missing/<=1200 entries and lower shrunk entries (never raises or adds)",
    )
    mode.add_argument(
        "--init-baseline",
        action="store_true",
        help="Write initial baseline JSON from files currently exceeding MAX_LINES",
    )
    args = parser.parse_args(argv)

    root = args.root.resolve()
    baseline_path = (
        args.baseline.resolve()
        if args.baseline is not None
        else root / "tools" / "file_size_baseline.json"
    )

    if args.init_baseline:
        entries = init_baseline(root, baseline_path)
        print(f"FILE SIZES INIT: wrote {len(entries)} baseline entries to {baseline_path}")
        return 0

    if args.prune_baseline:
        pruned = prune_baseline(root, baseline_path)
        print(f"FILE SIZES PRUNE: {len(pruned)} baseline entries remain in {baseline_path}")
        return 0

    violations, scanned = check_file_sizes(root, baseline_path)
    if not violations:
        baseline = load_baseline(baseline_path)
        print(f"FILE SIZES OK: {scanned} files checked, {len(baseline)} baselined (<= {MAX_LINES} cap)")
        return 0

    for v in violations:
        print(f"FAIL {v.path} [{v.kind}]: {v.detail}")
    print(f"FILE SIZES FAIL: {len(violations)} violation(s)")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
