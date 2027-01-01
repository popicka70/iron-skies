#!/usr/bin/env python3
"""What runs, what is merged, what is rebuilt: read from Git and the disk, never from memory.

    status.py                 jobs, worktrees, branches with unmerged work, game build, gate
    status.py --remote        also open pull requests (GitHub)
    status.py --next-number   first spec and ADR number that no branch uses (fetches origin)
    status.py --check-imports verify game/.godot/imported has every tracked .import dest_file
    status.py --check-worktree verify a worktree has LFS files, terrain links and import cache

Use its output for the final report and for a handover; do not keep a written status table.
"""

from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from jobs import table  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DLL = "game/.godot/mono/temp/bin/Debug/IronSkies.Game.dll"
IMPORTED = "game/.godot/imported"
TERRAIN = "game/assets/terrain"
LFS_POINTER = b"version https://git-lfs"
IMPORT_CMD = 'XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game --import'
_DEST_FILES_RE = re.compile(r"^dest_files=\[(.*?)\]", re.M | re.S)
_RES_PATH_RE = re.compile(r'"(res://[^"]+)"')
_IMPORT_STEM_RE = re.compile(r"^(.+-[0-9a-f]{32})\.[^/]+$")
_SOURCE_MD5_RE = re.compile(r'^source_md5="([0-9a-f]{32})"', re.M)


def git(*args: str, cwd: Path = ROOT) -> str:
    p = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True)
    return p.stdout.strip() if p.returncode == 0 else ""


def main_checkout() -> Path:
    common = git("rev-parse", "--path-format=absolute", "--git-common-dir")
    return Path(common).parent if common else ROOT


def _newest(checkout: Path, *patterns: str) -> tuple[float, str]:
    best = (0.0, "")
    for rel in git("ls-files", "--", *patterns, cwd=checkout).splitlines():
        try:
            best = max(best, ((checkout / rel).stat().st_mtime, rel))
        except OSError:
            continue
    return best


def _glslinc_change_time(checkout: Path) -> tuple[float, str]:
    """Latest real change time of tracked *.glslinc files (commit time when clean, mtime when dirty)."""
    incs = git("ls-files", "--", "game/assets/shaders/*.glslinc", cwd=checkout).splitlines()
    if not incs:
        return (0.0, "")
    dirty = set(git("diff", "--name-only", "--", *incs, cwd=checkout).splitlines())
    dirty |= set(git("diff", "--name-only", "--cached", "--", *incs, cwd=checkout).splitlines())
    best = (0.0, "")
    for rel in incs:
        try:
            if rel in dirty:
                ts = (checkout / rel).stat().st_mtime
            else:
                raw = git("log", "-1", "--format=%ct", "--", rel, cwd=checkout)
                ts = float(raw) if raw else (checkout / rel).stat().st_mtime
            best = max(best, (ts, rel))
        except (OSError, ValueError):
            continue
    return best


def import_cache_issues(checkout: Path) -> list[str]:
    """Check that every tracked non-terrain .import has its dest_files and current source_md5."""
    imports = git("ls-files", "--", "game/*.import", ":!game/assets/terrain/**", cwd=checkout).splitlines()
    if not imports:
        return []
    imported = checkout / IMPORTED
    if not imported.is_dir():
        return [f"import cache missing ({IMPORT_CMD})"]
    missing: list[str] = []
    stale: list[str] = []
    for rel in imports:
        imp = checkout / rel
        if not imp.is_file():
            continue
        m = _DEST_FILES_RE.search(imp.read_text(encoding="utf-8", errors="replace"))
        if not m:
            continue
        dests = _RES_PATH_RE.findall(m.group(1))
        if not dests:
            continue
        src = Path(str(imp)[:-7])
        src_mtime = src.stat().st_mtime if src.is_file() else 0.0
        need_hash = False
        for dest in dests:
            target = checkout / "game" / dest.removeprefix("res://")
            if not target.is_file():
                missing.append(dest)
                need_hash = False
                break
            if src_mtime > target.stat().st_mtime:
                need_hash = True
        if need_hash and dests[0].startswith("res://.godot/imported/"):
            sm = _IMPORT_STEM_RE.match(dests[0].removeprefix("res://.godot/imported/"))
            if sm:
                md5_path = imported / f"{sm.group(1)}.md5"
                if not md5_path.is_file():
                    stale.append(rel[:-7])
                else:
                    mm = _SOURCE_MD5_RE.search(md5_path.read_text(encoding="utf-8", errors="replace"))
                    if not mm or mm.group(1) != hashlib.md5(src.read_bytes()).hexdigest():
                        stale.append(rel[:-7])
    out: list[str] = []
    if missing:
        out.append(f"import cache INCOMPLETE: {len(missing)} missing file(s) (e.g. {missing[0]}) ({IMPORT_CMD})")
    if stale:
        out.append(f"import cache STALE: {len(stale)} asset(s) changed since import (e.g. {stale[0]}) ({IMPORT_CMD})")
    newest_inc, inc_source = _glslinc_change_time(checkout)
    cloud_res = list(imported.glob("volumetric_clouds_*.res"))
    if newest_inc and cloud_res and newest_inc > min(f.stat().st_mtime for f in cloud_res):
        out.append(
            f"compute shader cache STALE: {inc_source} is newer than volumetric_clouds_*.res "
            f"(rm -f game/.godot/imported/volumetric_clouds_*.{{res,md5}} && {IMPORT_CMD})"
        )
    return out


def build_state(checkout: Path) -> list[str]:
    """Problems with the compiled game and the import cache of a checkout; empty when fresh."""
    out = []
    dll = checkout / DLL
    newest, source = _newest(checkout, "game/*.cs", "src/IronSkies.FlightModel/*.cs", "*.csproj")
    if not dll.is_file():
        out.append("game not built (dotnet build game/IronSkies.Game.csproj)")
    elif newest > dll.stat().st_mtime:
        out.append(f"game build is STALE: {source} is newer (dotnet build game/IronSkies.Game.csproj)")
    out += import_cache_issues(checkout)
    return out


def remote_main_sha(checkout: Path) -> str:
    """Live commit SHA of refs/heads/main on origin via ls-remote; empty when offline/unreachable."""
    try:
        p = subprocess.run(
            ["git", "-C", str(checkout), "ls-remote", "origin", "refs/heads/main"],
            capture_output=True, text=True, timeout=5,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    if p.returncode != 0 or not p.stdout.strip():
        return ""
    sha = p.stdout.split()[0]
    return sha if re.fullmatch(r"[0-9a-f]{40}", sha) else ""


def remote_main_issues(checkout: Path, remote_sha: str | None = None) -> list[str]:
    """Flag when HEAD does not contain GitHub origin/main (catches unfetched merges/swarm PRs)."""
    sha = remote_main_sha(checkout) if remote_sha is None else remote_sha
    if not sha:
        return []
    anc = subprocess.run(
        ["git", "-C", str(checkout), "merge-base", "--is-ancestor", sha, "HEAD"],
        capture_output=True,
    )
    if anc.returncode != 0:
        return [f"HEAD is behind GitHub origin/main ({sha[:9]}; fetch and rebuild)"]
    return []


def owner_checkout_issues(checkout: Path) -> list[str]:
    """Branch, sync, and build/import issues on the owner's checkout; empty when fresh on main."""
    out: list[str] = []
    branch = git("branch", "--show-current", cwd=checkout)
    if branch and branch != "main":
        out.append(f"on branch '{branch}' (not main)")
    elif not branch and git("rev-parse", "--verify", "--quiet", "HEAD", cwd=checkout):
        out.append("detached HEAD (not main)")
    behind = git("rev-list", "--count", "HEAD..origin/main", cwd=checkout)
    if behind not in ("", "0"):
        out.append(f"{behind} commits behind origin/main")
    out += build_state(checkout)
    return out


def worktrees() -> list[tuple[Path, str]]:
    rows, path = [], None
    for line in git("worktree", "list", "--porcelain").splitlines():
        if line.startswith("worktree "):
            path = Path(line[9:])
        elif line.startswith("branch ") and path:
            rows.append((path, line[7:].removeprefix("refs/heads/")))
    return rows


def unmerged() -> list[tuple[str, int]]:
    """Local branches with commits that are not on origin/main."""
    names = git("branch", "--no-merged", "origin/main", "--format=%(refname:short)").splitlines()
    return [(n, int(git("rev-list", "--count", f"origin/main..{n}") or 0)) for n in names]


def next_number(folder: str) -> str:
    """First free number in docs/<folder> over main, all remote branches and the unmerged local ones."""
    refs = git("for-each-ref", "--no-merged", "origin/main", "--format=%(refname)",
               "refs/heads", "refs/remotes").splitlines()
    used = [0]
    for ref in ["refs/remotes/origin/main", *refs]:
        names = git("ls-tree", "--name-only", ref, f"docs/{folder}/").splitlines()
        used += [int(m.group(1)) for n in names if (m := re.search(r"/(\d{4})-[^/]*$", n))]
    for path, _ in worktrees():  # files that are not committed yet
        used += [int(p.name[:4]) for p in (path / "docs" / folder).glob("[0-9][0-9][0-9][0-9]-*.md")]
    return f"{max(used) + 1:04d}"


def worktree_gaps(checkout: Path, main: Path) -> list[str]:
    """What a worktree still lacks before a build, a capture or a gate; empty when it is ready."""
    out = []
    pointers = 0
    for rel in git("ls-files", "--", "game/assets/aircraft/*.glb", cwd=checkout).splitlines():
        try:
            with (checkout / rel).open("rb") as fh:
                pointers += fh.read(len(LFS_POINTER)) == LFS_POINTER
        except OSError:
            continue
    if pointers:
        out.append(f"{pointers} models are Git LFS pointers")
    if not (checkout / IMPORTED).is_dir():
        out.append("no import cache")
    here, there = (sum(1 for d in (c / TERRAIN).glob("*") if d.is_dir()) for c in (checkout, main))
    if here < there:
        out.append(f"{there - here} terrain sets missing")
    missing_region = 0
    for sub in ("forests", "structures", "water", "osm"):
        for src in (main / TERRAIN).glob(f"*/{sub}"):
            if not src.is_dir():
                continue
            dst_region = checkout / TERRAIN / src.parent.name
            if dst_region.is_dir() and not dst_region.is_symlink() and not (dst_region / sub).is_dir():
                missing_region += 1
    if missing_region:
        out.append(f"{missing_region} terrain region data link(s) missing")
    return out


def attention() -> list[str]:
    """Short list for the start of a session: only what needs attention."""
    main = main_checkout()
    out = table(False, recent_hours=24)
    if ROOT != main and (gaps := worktree_gaps(ROOT, main)):
        out.append(f"this worktree is not ready ({', '.join(gaps)}): before a build, capture or gate "
                   "run `tools/new_worktree.sh --here`")
    out += [f"owner's checkout: {x}" for x in owner_checkout_issues(main)]
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--remote", action="store_true")
    parser.add_argument("--next-number", action="store_true")
    parser.add_argument("--check-imports", action="store_true")
    parser.add_argument("--check-worktree", action="store_true")
    args = parser.parse_args(argv)
    if args.check_imports:
        issues = import_cache_issues(ROOT)
        for line in issues:
            print(line)
        return 1 if issues else 0
    if args.check_worktree:
        checkout = main_checkout()
        if ROOT.resolve() != checkout.resolve():
            gaps = worktree_gaps(ROOT, checkout)
            if not (checkout / IMPORTED).is_dir():
                gaps = [g for g in gaps if g != "no import cache"]
            if gaps:
                print(f"worktree is not ready ({', '.join(gaps)}); run `tools/new_worktree.sh --here`")
                return 1
        return 0
    if args.next_number:
        git("fetch", "-q", "origin")
        print(f"spec {next_number('specs')}\nadr {next_number('adr')}")
        return 0
    checkout = main_checkout()
    print(f"# State at {datetime.now():%Y-%m-%d %H:%M}\n\n## Jobs")
    print("\n".join(table(False)) or "none running")
    print("\n## Worktrees")
    for path, branch in worktrees():
        dirty = len(git("status", "--porcelain", cwd=path).splitlines())
        ahead = git("rev-list", "--count", f"origin/main..{branch}") or "?"
        merged = "on main" if branch == "main" else "merged or empty" if ahead == "0" else f"NOT merged, {ahead} commits"
        print(f"{path}: {branch}, {merged}, {dirty} changed files")
    print("\n## Local branches with unmerged commits")
    print("\n".join(f"{n}: {c} commits" for n, c in unmerged()) or "none")
    merged = git("branch", "--merged", "origin/main", "--format=%(refname:short)").splitlines()
    print(f"({len([m for m in merged if m != 'main'])} merged branches still exist locally)")
    print(f"\n## Owner's checkout ({checkout})")
    branch = git("branch", "--show-current", cwd=checkout) or "(detached HEAD)"
    branch_note = f"branch {branch}" + (" (NOT main)" if branch != "main" else "")
    head = git("log", "-1", "--format=%h %s", cwd=checkout)
    behind = git("rev-list", "--count", "HEAD..origin/main", cwd=checkout)
    print(f"{branch_note}; HEAD {head}; {behind or '?'} commits behind origin/main")
    if args.remote:
        for issue in remote_main_issues(checkout):
            print(issue)
    print("\n".join(build_state(checkout)) or "game build and import cache are fresh")
    gates = sorted(checkout.glob("build/gates/2*/summary.tsv"))
    gates += [g for p, _ in worktrees() if p != checkout for g in p.glob("build/gates/2*/summary.tsv")]
    if gates:
        last = max(gates, key=lambda g: g.stat().st_mtime)
        rows = [r.split("\t") for r in last.read_text(encoding="utf-8").splitlines()]
        failed = [r[0] for r in rows if len(r) > 1 and r[1] == "FAIL"]
        print(f"\n## Last gate\n{last.parent}: {len(rows)} checks, "
              + (f"FAILED: {', '.join(failed)}" if failed else "all passed"))
    if args.remote:
        print("\n## Open pull requests", flush=True)
        subprocess.run(["gh", "pr", "list"], cwd=ROOT, check=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
