#!/usr/bin/env python3
"""Resolve the usual conflicts when merging main into a landmark lane (run inside the worktree, mid-merge).

- docs/art/landmark-references.md, docs/specs/0010-europe-structures.md: keep both sides (lane first).
- game/assets/landmarks/precincts.tres: union of dictionary entries, lane first, no duplicate keys,
  no trailing comma before the closing "})".
- docs/assets-and-licensing.md: main's file, plus the rows the lane added or changed relative to the merge
  base (keyed by the first table cell). Never keep-both: that resurrected pre-ADR-0015 CC BY rows once.
Stages the resolved files; the caller commits.
"""
import re
import subprocess
import sys


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def union_text(path):
    s = open(path).read()
    s = re.sub(r"<<<<<<< HEAD\n(.*?)=======\n(.*?)>>>>>>> main\n", lambda m: m.group(1) + m.group(2), s, flags=re.S)
    assert "<<<<<<<" not in s and ">>>>>>>" not in s, path
    open(path, "w").write(s)


def union_precincts(path):
    s = open(path).read()

    def merge(m):
        seen, out = set(), []
        for line in (m.group(1) + "\n" + m.group(2)).splitlines():
            if not line.strip():
                continue
            key = line.split(":")[0]
            if key in seen:
                continue
            seen.add(key)
            out.append(line if line.rstrip().endswith(",") else line.rstrip() + ",")
        return "\n".join(out) + "\n"

    s = re.sub(r"<<<<<<< HEAD\n(.*?)\n=======\n(.*?)>>>>>>> main\n", merge, s, flags=re.S)
    s = re.sub(r",\n\}\)", "\n})", s)
    assert "<<<<<<<" not in s, path
    open(path, "w").write(s)


def licensing(path):
    base = git("merge-base", "HEAD", "MERGE_HEAD").strip()
    def rows(text):
        return {l.split("|")[1].strip(): l for l in text.splitlines() if l.startswith("| `")}
    base_rows = rows(git("show", f"{base}:{path}"))
    lane_rows = rows(git("show", f"HEAD:{path}"))
    s = git("show", f"MERGE_HEAD:{path}")
    main_rows = rows(s)
    anchor = next(l for l in s.splitlines() if l.startswith("| `game/assets/landmarks/precincts.tres`"))
    for key, line in lane_rows.items():
        if base_rows.get(key) == line:
            continue                      # untouched by the lane
        if key in main_rows:
            s = s.replace(main_rows[key], line)   # lane changed an existing row
        else:
            s = s.replace(anchor, line + "\n" + anchor, 1)
    open(path, "w").write(s)


def main():
    unmerged = git("diff", "--name-only", "--diff-filter=U").split()
    for path in unmerged:
        if path in ("docs/art/landmark-references.md", "docs/specs/0010-europe-structures.md"):
            union_text(path)
        elif path == "game/assets/landmarks/precincts.tres":
            union_precincts(path)
        elif path == "docs/assets-and-licensing.md":
            licensing(path)
        else:
            print(f"unhandled conflict: {path}", file=sys.stderr)
            continue
        git("add", path)
        print(f"resolved {path}")
    left = git("diff", "--name-only", "--diff-filter=U").split()
    if left:
        print("still unmerged: " + " ".join(left), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
