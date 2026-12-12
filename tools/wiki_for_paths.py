#!/usr/bin/env python3
"""Match repository file paths against docs/wiki/*.md frontmatter covers globs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys


def parse_frontmatter(text: str) -> dict[str, object]:
    """Extract simple YAML-style frontmatter fields (updated, covers, related_*)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}

    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return {}

    data: dict[str, object] = {}
    current_list_key: str | None = None
    for raw in lines[1:end_idx]:
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("- ") and current_list_key is not None:
            val = stripped[2:].strip().strip('"').strip("'")
            cast_list = data.setdefault(current_list_key, [])
            if isinstance(cast_list, list):
                cast_list.append(val)
            continue

        if ":" in stripped:
            key, rest = stripped.split(":", 1)
            key = key.strip()
            rest = rest.strip()
            if not rest:
                data[key] = []
                current_list_key = key
            else:
                current_list_key = None
                if rest.startswith("[") and rest.endswith("]"):
                    items = [
                        x.strip().strip('"').strip("'")
                        for x in rest[1:-1].split(",")
                        if x.strip()
                    ]
                    data[key] = items
                else:
                    data[key] = rest.strip('"').strip("'")
    return data


def _glob_to_regex(pattern: str) -> re.Pattern[str]:
    norm = pattern.strip().lstrip("./").replace("\\", "/")
    regex_parts: list[str] = ["^"]
    i = 0
    n = len(norm)
    while i < n:
        if norm[i : i + 2] == "**":
            if i + 2 < n and norm[i + 2] == "/":
                regex_parts.append("(?:.+/)?")
                i += 3
            else:
                regex_parts.append(".*")
                i += 2
        elif norm[i] == "*":
            regex_parts.append("[^/]*")
            i += 1
        elif norm[i] == "?":
            regex_parts.append("[^/]")
            i += 1
        else:
            regex_parts.append(re.escape(norm[i]))
            i += 1
    regex_parts.append("$")
    return re.compile("".join(regex_parts))


def glob_matches(pattern: str, rel_path: str) -> bool:
    """Match a repo-relative POSIX path against a glob pattern supporting **."""
    norm_path = rel_path.strip().lstrip("./").replace("\\", "/")
    if pattern.strip() == "*":
        return True
    return _glob_to_regex(pattern).match(norm_path) is not None


def _page_title(text: str, fallback: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return fallback


def find_wiki_matches(repo_root: Path, paths: list[str]) -> list[dict[str, object]]:
    """Return matched wiki metadata sorted with specific matches before wildcard '*' pages."""
    wiki_dir = repo_root / "docs" / "wiki"
    if not wiki_dir.is_dir():
        return []

    norm_paths = [p.strip().lstrip("./").replace("\\", "/") for p in paths if p.strip()]
    results: list[dict[str, object]] = []
    for page in sorted(wiki_dir.glob("*.md")):
        if page.name == "INDEX.md":
            continue
        text = page.read_text(encoding="utf-8")
        fm = parse_frontmatter(text)
        covers = fm.get("covers")
        if not isinstance(covers, list) or not covers:
            continue

        matched_files: list[str] = []
        specificity = 0
        for target in norm_paths:
            for pat in covers:
                if glob_matches(str(pat), target):
                    if target not in matched_files:
                        matched_files.append(target)
                    if str(pat).strip() != "*":
                        specificity = 1

        if matched_files:
            rel_page = page.relative_to(repo_root).as_posix()
            results.append(
                {
                    "page": rel_page,
                    "title": _page_title(text, page.stem),
                    "updated": fm.get("updated", ""),
                    "related_adrs": fm.get("related_adrs", []),
                    "related_specs": fm.get("related_specs", []),
                    "matched_files": matched_files,
                    "specificity": specificity,
                }
            )

    results.sort(key=lambda item: (-int(item["specificity"]), str(item["page"])))
    return results


def _git_diff_paths(repo_root: Path, base_ref: str) -> list[str]:
    proc = subprocess.run(
        ["git", "-C", str(repo_root), "diff", "--name-only", f"{base_ref}...HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"git diff failed ({proc.returncode})")
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="*", help="Repo-relative paths to look up")
    parser.add_argument(
        "--git-diff",
        dest="git_diff",
        default=None,
        help="Match files changed in git diff <base>...HEAD",
    )
    parser.add_argument(
        "--root",
        default=None,
        help="Repository root (defaults to parent of tools/)",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args(argv)

    repo_root = (
        Path(args.root).resolve()
        if args.root
        else Path(__file__).resolve().parent.parent
    )

    paths = list(args.paths)
    if args.git_diff:
        try:
            paths.extend(_git_diff_paths(repo_root, args.git_diff))
        except RuntimeError as exc:
            print(f"wiki_for_paths: {exc}", file=sys.stderr)
            return 2

    if not paths:
        parser.print_help(sys.stderr)
        return 2

    matches = find_wiki_matches(repo_root, paths)
    if args.json:
        print(json.dumps(matches, indent=2))
        return 0

    if not matches:
        print("No L2 wiki pages matched the given paths.")
        return 0

    for item in matches:
        adrs = ", ".join(item["related_adrs"]) if item["related_adrs"] else "-"
        specs = ", ".join(item["related_specs"]) if item["related_specs"] else "-"
        files = ", ".join(item["matched_files"][:4])
        if len(item["matched_files"]) > 4:
            files += f" (+{len(item['matched_files']) - 4} more)"
        print(f"{item['page']}  [{item['title']}]")
        print(f"  matched: {files} | ADRs: {adrs} | specs: {specs}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
