#!/usr/bin/env python3
"""Check documentation health: internal links, spec/ADR/wiki indexes, and line/frontmatter budgets."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import re
import sys

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from wiki_for_paths import parse_frontmatter  # noqa: E402

LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)]+)\)")
INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
FILE_MAP_HEADING_RE = re.compile(r"^##\s+.*\bfile map\b", re.I)
CONCRETE_REPO_PATH_RE = re.compile(
    r"^(?:src|game|tools|tests|docs|art|theatres|content)/[A-Za-z0-9_./-]+$"
)

MAX_AGENTS_LINES = 180
MAX_WIKI_INDEX_LINES = 120
MAX_WIKI_PAGE_LINES = 250
HARD_KINDS = {"duplicate-number"}  # fails even with --warn-only: renumbering after the merge breaks links


@dataclass(frozen=True)
class DocIssue:
    path: str
    kind: str
    detail: str


def _strip_code(text: str) -> list[tuple[int, str]]:
    """Return 1-based lines outside fenced ``` blocks and without inline code spans."""
    out: list[tuple[int, str]] = []
    in_fence = False
    for lineno, raw in enumerate(text.splitlines(), start=1):
        stripped = raw.lstrip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        cleaned = INLINE_CODE_RE.sub("", raw)
        out.append((lineno, cleaned))
    return out


def _is_external_or_anchor(target: str) -> bool:
    return (
        not target
        or target.startswith("#")
        or target.startswith("http://")
        or target.startswith("https://")
        or target.startswith("mailto:")
        or target.startswith("file://")
        or target.startswith("conversation://")
        or target.startswith("sidecar://")
    )


def _check_links(repo_root: Path, md_files: list[Path], issues: list[DocIssue]) -> None:
    for md_path in md_files:
        text = md_path.read_text(encoding="utf-8")
        rel_src = md_path.relative_to(repo_root).as_posix()
        for lineno, line in _strip_code(text):
            for match in LINK_RE.finditer(line):
                raw_target = match.group(1).strip()
                if raw_target.startswith("<") and ">" in raw_target:
                    raw_target = raw_target[1 : raw_target.index(">")].strip()
                else:
                    raw_target = raw_target.split()[0]
                if _is_external_or_anchor(raw_target):
                    continue
                target_no_frag = raw_target.split("#", 1)[0]
                if not target_no_frag:
                    continue
                resolved = (md_path.parent / target_no_frag).resolve()
                try:
                    resolved.relative_to(repo_root)
                except ValueError:
                    issues.append(
                        DocIssue(rel_src, "link-escape", f"line {lineno}: {raw_target}")
                    )
                    continue
                if not resolved.exists():
                    issues.append(
                        DocIssue(rel_src, "broken-link", f"line {lineno}: {raw_target}")
                    )


def _check_index(
    repo_root: Path,
    index_path: Path,
    entries: list[Path],
    kind: str,
    issues: list[DocIssue],
) -> None:
    if not index_path.is_file():
        issues.append(DocIssue(index_path.relative_to(repo_root).as_posix(), "missing-index", "index file missing"))
        return
    index_text = index_path.read_text(encoding="utf-8")
    rel_idx = index_path.relative_to(repo_root).as_posix()
    for entry in entries:
        if entry.name not in index_text:
            issues.append(
                DocIssue(rel_idx, kind, f"unindexed {entry.relative_to(repo_root).as_posix()}")
            )


def _check_numbers(repo_root: Path, entries: list[Path], issues: list[DocIssue]) -> None:
    """Parallel lanes can take the same number; the files then merge without a conflict."""
    seen: dict[str, Path] = {}
    for entry in entries:
        first = seen.setdefault(entry.name[:4], entry)
        if first is not entry:
            issues.append(DocIssue(entry.relative_to(repo_root).as_posix(), "duplicate-number",
                                   f"{entry.name[:4]} is also {first.name}"))


def _check_playbook_file_maps(repo_root: Path, issues: list[DocIssue]) -> None:
    """Verify concrete repo-relative paths listed in `## ... File map` tables of docs/*-playbook.md."""
    docs_dir = repo_root / "docs"
    if not docs_dir.is_dir():
        return
    for playbook in sorted(docs_dir.glob("*-playbook.md")):
        rel_src = playbook.relative_to(repo_root).as_posix()
        in_fence = False
        in_map = False
        for lineno, raw in enumerate(playbook.read_text(encoding="utf-8").splitlines(), start=1):
            stripped = raw.lstrip()
            if stripped.startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            if FILE_MAP_HEADING_RE.match(stripped):
                in_map = True
                continue
            if in_map and stripped.startswith("## "):
                in_map = False
                continue
            if not in_map or not stripped.startswith("|"):
                continue
            for match in INLINE_CODE_RE.finditer(raw):
                token = match.group(0)[1:-1].strip()
                if CONCRETE_REPO_PATH_RE.match(token) and not (repo_root / token).exists():
                    issues.append(
                        DocIssue(rel_src, "missing-file-map-path", f"line {lineno}: {token}")
                    )


def _check_wiki_and_budgets(repo_root: Path, issues: list[DocIssue]) -> None:
    agents = repo_root / "AGENTS.md"
    if agents.is_file():
        count = len(agents.read_text(encoding="utf-8").splitlines())
        if count > MAX_AGENTS_LINES:
            issues.append(
                DocIssue("AGENTS.md", "line-budget", f"{count} > {MAX_AGENTS_LINES} lines")
            )

    wiki_dir = repo_root / "docs" / "wiki"
    if not wiki_dir.is_dir():
        return

    wiki_index = wiki_dir / "INDEX.md"
    if wiki_index.is_file():
        count = len(wiki_index.read_text(encoding="utf-8").splitlines())
        if count > MAX_WIKI_INDEX_LINES:
            issues.append(
                DocIssue("docs/wiki/INDEX.md", "line-budget", f"{count} > {MAX_WIKI_INDEX_LINES} lines")
            )

    wiki_pages = sorted(p for p in wiki_dir.glob("*.md") if p.name != "INDEX.md")
    _check_index(repo_root, wiki_index, wiki_pages, "orphan-wiki", issues)

    for page in wiki_pages:
        text = page.read_text(encoding="utf-8")
        rel_page = page.relative_to(repo_root).as_posix()
        count = len(text.splitlines())
        if count > MAX_WIKI_PAGE_LINES:
            issues.append(
                DocIssue(rel_page, "line-budget", f"{count} > {MAX_WIKI_PAGE_LINES} lines")
            )
        fm = parse_frontmatter(text)
        updated = str(fm.get("updated", "")).strip()
        if not DATE_RE.match(updated):
            issues.append(
                DocIssue(rel_page, "frontmatter", "missing/invalid 'updated: YYYY-MM-DD'")
            )
        covers = fm.get("covers")
        if not isinstance(covers, list) or not covers:
            issues.append(
                DocIssue(rel_page, "frontmatter", "missing/empty 'covers:' glob list")
            )


def check_docs(repo_root: Path) -> list[DocIssue]:
    issues: list[DocIssue] = []

    md_files: list[Path] = []
    agents = repo_root / "AGENTS.md"
    if agents.is_file():
        md_files.append(agents)
    docs_dir = repo_root / "docs"
    if docs_dir.is_dir():
        md_files.extend(sorted(docs_dir.rglob("*.md")))

    _check_links(repo_root, md_files, issues)

    specs_dir = docs_dir / "specs"
    if specs_dir.is_dir():
        spec_files = sorted(
            p for p in specs_dir.glob("*.md") if re.match(r"^\d{4}-", p.name)
        )
        _check_index(repo_root, specs_dir / "README.md", spec_files, "orphan-spec", issues)
        _check_numbers(repo_root, spec_files, issues)

    adr_dir = docs_dir / "adr"
    if adr_dir.is_dir():
        adr_files = sorted(
            p for p in adr_dir.glob("*.md") if re.match(r"^\d{4}-", p.name)
        )
        _check_index(repo_root, adr_dir / "README.md", adr_files, "orphan-adr", issues)
        _check_numbers(repo_root, adr_files, issues)

    _check_playbook_file_maps(repo_root, issues)
    _check_wiki_and_budgets(repo_root, issues)
    return issues


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--warn-only",
        action="store_true",
        help="Report issues cleanly and exit 0 for warning-only CI gates",
    )
    parser.add_argument(
        "--root",
        default=None,
        help="Repository root (defaults to parent of tools/)",
    )
    args = parser.parse_args(argv)

    repo_root = (
        Path(args.root).resolve()
        if args.root
        else Path(__file__).resolve().parent.parent
    )
    issues = check_docs(repo_root)
    if not issues:
        print("DOCS OK: 0 issues")
        return 0

    for issue in issues:
        print(f"WARN {issue.path} [{issue.kind}]: {issue.detail}")

    if args.warn_only and not any(i.kind in HARD_KINDS for i in issues):
        print(f"DOCS WARN: {len(issues)} issue(s)")
        return 0

    print(f"DOCS FAIL: {len(issues)} issue(s)")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
