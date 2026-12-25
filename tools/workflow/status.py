#!/usr/bin/env python3
"""What runs, what is merged, what is rebuilt: read from Git and the disk, never from memory.

    status.py             jobs, worktrees, branches with unmerged work, game build, gate
    status.py --remote    also open pull requests (GitHub)
    status.py --next-number   first spec and ADR number that no branch uses (fetches origin)

Use its output for the final report and for a handover; do not keep a written status table.
"""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from jobs import table  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DLL = "game/.godot/mono/temp/bin/Debug/IronSkies.Game.dll"
IMPORTED = "game/.godot/imported"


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


def build_state(checkout: Path) -> list[str]:
    """Problems with the compiled game and the import cache of a checkout; empty when fresh."""
    out = []
    dll = checkout / DLL
    newest, source = _newest(checkout, "game/*.cs", "src/IronSkies.FlightModel/*.cs", "*.csproj")
    if not dll.is_file():
        out.append("game not built (dotnet build game/IronSkies.Game.csproj)")
    elif newest > dll.stat().st_mtime:
        out.append(f"game build is STALE: {source} is newer (dotnet build game/IronSkies.Game.csproj)")
    imported = checkout / IMPORTED
    if imported.is_dir():
        stamp = max((f.stat().st_mtime for f in imported.glob("*.glb-*.scn")), default=0.0)
        newest, source = _newest(checkout, "game/assets/*.glb")
        if stamp and newest > stamp:
            out.append(f'import cache may be STALE: {source} is newer (XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game --import)')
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


def attention() -> list[str]:
    """Short list for the start of a session: only what needs attention."""
    main = main_checkout()
    out = table(False)
    out += [f"owner's checkout: {x}" for x in build_state(main)]
    behind = git("rev-list", "--count", "HEAD..origin/main", cwd=main)
    if behind not in ("", "0"):
        out.append(f"owner's checkout is {behind} commits behind origin/main")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--remote", action="store_true")
    parser.add_argument("--next-number", action="store_true")
    args = parser.parse_args(argv)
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
    head = git("log", "-1", "--format=%h %s", cwd=checkout)
    behind = git("rev-list", "--count", "HEAD..origin/main", cwd=checkout)
    print(f"HEAD {head}; {behind or '?'} commits behind origin/main")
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
