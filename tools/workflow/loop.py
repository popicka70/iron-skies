#!/usr/bin/env python3
"""Referee of a closed improvement loop: an agent changes files, this tool measures and decides.

    loop.py list                                    loop definitions and their parameters
    loop.py start <definition> [--set key=value]    measure the starting point (feature branch, clean scope)
    loop.py step -m "<what changed and why>"        build, measure, then KEEP (commit) or REVERT
    loop.py report                                  score history as Markdown, for the pull request

The agent never judges its own work. A step is kept only if every check passes, no metric gets worse
beyond its tolerance and a primary metric improves. A rejected attempt is saved under the run folder
before it is undone. Files that decide the score (gates, tests, baselines, this tool) are out of reach.

Exit codes: 0 kept or goal reached, 1 reverted, 3 problem to fix first (nothing undone), 10 stop.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import sys
import time
import tomllib

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]

from transcripts import STATE_DIR  # noqa: E402
from wiki_for_paths import glob_matches  # noqa: E402

DEFINITIONS = Path(__file__).with_name("loops")
PROTECTED = (
    "tools/check_*", "tools/run_gates.sh", "tools/run_python_tests.py", "tools/*_score.py",
    "tools/pacing_*", "tools/cockpit_geometry/**", "tools/blender/check_*", "tools/workflow/**",
    "tools/file_size_baseline.json", "tests/**", "art/aircraft/*/cockpit_geometry.toml",
    "art/aircraft/*/blueprint.json", ".claude/**", ".opencode/**", "AGENTS.md", "CLAUDE.md",
)
KEEP, REVERT, PROBLEM, STOP = 0, 1, 3, 10


class Problem(Exception):
    """The step cannot be judged; the agent has to fix something first."""


@dataclass
class Metric:
    id: str
    command: str
    goal: str
    primary: bool
    pattern: str
    json: str
    key: list[str]
    target: float | None
    tolerance: float
    min_gain: float
    repeat: int


def load_definition(name: str, values: dict[str, str]) -> dict:
    path = DEFINITIONS / f"{name}.toml"
    if not path.is_file():
        raise Problem(f"no loop definition '{name}' (see loop.py list)")
    text = path.read_text(encoding="utf-8")
    params = tomllib.loads(text).get("params", [])
    if set(values) != set(params):
        raise Problem(f"'{name}' needs --set for: {', '.join(params) or 'nothing'}")
    for key, value in values.items():
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", value):
            raise Problem(f"invalid value for {key}: {value!r}")
        text = text.replace("{" + key + "}", value)
    d = tomllib.loads(text)
    d["metric"] = [Metric(
        id=m["id"], command=m.get("command", ""), goal=m["goal"], primary=m.get("primary", False),
        pattern=m.get("pattern", ""), json=m.get("json", ""), key=m.get("key", []), target=m.get("target"),
        tolerance=m.get("tolerance", 0.0), min_gain=m.get("min_gain", 0.0), repeat=m.get("repeat", 1),
    ) for m in d["metric"]]
    if not any(m.primary for m in d["metric"]) or any(m.goal not in ("min", "max") for m in d["metric"]):
        raise Problem(f"'{name}': needs a primary metric, and goal must be min or max")
    return d


class Repo:
    def __init__(self) -> None:
        self.root = Path(self._git("rev-parse", "--show-toplevel", cwd=Path.cwd()))
        self.branch = self._git("branch", "--show-current")
        if self.branch in ("", "main"):
            raise Problem("run a loop in a worktree on a feature branch (tools/new_worktree.sh)")

    def _git(self, *args: str, cwd: Path | None = None) -> str:
        p = subprocess.run(["git", "-C", str(cwd or self.root), *args], capture_output=True, text=True)
        if p.returncode:
            raise Problem(f"git {args[0]}: {p.stderr.strip()}")
        return p.stdout.strip("\n")

    def changed(self) -> list[str]:
        tracked = self._git("diff", "--name-only", "-z", "HEAD").split("\0")
        new = self._git("ls-files", "--others", "--exclude-standard", "-z").split("\0")
        return sorted({p for p in tracked + new if p})

    def commit(self, paths: list[str], message: str) -> str:
        self._git("add", "-A", "--", *paths)
        self._git("commit", "-q", "-m", message, "--", *paths)
        return self._git("rev-parse", "--short", "HEAD")

    def undo(self, paths: list[str], keep_in: Path) -> None:
        """Copy the attempt into the run folder, then put the paths back to HEAD."""
        known = set(self._git("ls-tree", "-r", "--name-only", "-z", "HEAD").split("\0"))
        for rel in paths:
            source = self.root / rel
            if source.is_file():
                copy = keep_in / rel
                copy.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, copy)
        self._git("reset", "-q", "--", *paths)
        for rel in paths:
            if rel in known:
                self._git("checkout", "-q", "HEAD", "--", rel)
            else:
                (self.root / rel).unlink(missing_ok=True)


def in_scope(path: str, scope: list[str]) -> bool:
    return (any(glob_matches(g, path) for g in scope)
            and not any(glob_matches(g, path) for g in PROTECTED))


def run(command: str, cwd: Path, log: Path, timeout: float) -> tuple[int, str]:
    """Run a definition's command through bash with pipefail; output goes to the log as well."""
    try:
        p = subprocess.run(["bash", "-o", "pipefail", "-c", command], cwd=cwd, timeout=timeout,
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        code, out = p.returncode, p.stdout.decode("utf-8", "replace")
    except subprocess.TimeoutExpired as exc:
        code, out = 124, (exc.stdout or b"").decode("utf-8", "replace")
    with log.open("a", encoding="utf-8") as fh:
        fh.write(f"$ {command}\n{out}\n[exit {code}]\n")
    return code, out


def artifact_hashes(root: Path, globs: list[str]) -> dict[str, str]:
    files = sorted({p for g in globs for p in root.glob(g) if p.is_file()})
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}


def read_metric(m: Metric, root: Path, log: Path, timeout: float) -> float:
    values = []
    for _ in range(m.repeat):
        if m.json and m.command:
            (root / m.json).unlink(missing_ok=True)  # an old report must not count as a new result
        code, out = run(m.command, root, log, timeout) if m.command else (0, "")
        try:
            if m.json:
                value = json.loads((root / m.json).read_text(encoding="utf-8"))
                for key in m.key:
                    value = value[int(key)] if isinstance(value, list) else value[key]
            else:
                value = re.findall(m.pattern, out, re.M)[-1]
            values.append(float(value))
        except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
            raise Problem(f"metric '{m.id}' gave no number (exit {code}, {exc!r}), log: {log}") from None
    return statistics.median(values)


def measure(d: dict, root: Path, log: Path, old_artifacts: dict[str, str] | None) -> tuple[dict, list[str], dict]:
    """Build and measure: (metric values, failed checks, artifact hashes)."""
    timeout = 60.0 * d.get("limits", {}).get("command_minutes", 60)
    build = d.get("build", {})
    if build:
        code, _ = run(build["command"], root, log, timeout)
        if code:
            raise Problem(f"build failed (exit {code}), log: {log}")
    artifacts = artifact_hashes(root, build.get("artifacts", []))
    if build.get("artifacts") and not artifacts:
        raise Problem("the build left none of its artifacts")
    if old_artifacts and artifacts == old_artifacts:
        raise Problem("the build output did not change: the edit has no effect, or the build used old input")
    values = {m.id: read_metric(m, root, log, timeout) for m in d["metric"]}
    failed = [c for c in d.get("checks", []) if run(c, root, log, timeout)[0]]
    return values, failed, artifacts


def judge(metrics: list[Metric], best: dict[str, float], now: dict[str, float],
          failed: list[str]) -> tuple[bool, str]:
    """Whether to keep a step, and why."""
    if failed:
        return False, "check failed: " + "; ".join(failed)
    gain = {m.id: (best[m.id] - now[m.id]) * (1 if m.goal == "min" else -1) for m in metrics}
    worse = [m.id for m in metrics if gain[m.id] < -m.tolerance]
    if worse:
        return False, "worse: " + ", ".join(f"{i} {best[i]:g} -> {now[i]:g}" for i in worse)
    better = [m.id for m in metrics if m.primary and gain[m.id] > m.min_gain]
    if not better:
        return False, "no primary metric improved"
    return True, "better: " + ", ".join(f"{i} {best[i]:g} -> {now[i]:g}" for i in better)


def reached(metrics: list[Metric], now: dict[str, float]) -> bool:
    goals = [m for m in metrics if m.target is not None]
    return bool(goals) and all(now[m.id] <= m.target if m.goal == "min" else now[m.id] >= m.target
                               for m in goals)


def run_dir(repo: Repo) -> Path:
    return STATE_DIR / "loops" / repo.branch.replace("/", "__")


def load_state(repo: Repo) -> dict:
    try:
        return json.loads((run_dir(repo) / "state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise Problem(f"no loop started on branch {repo.branch}") from None


def save_state(repo: Repo, state: dict) -> None:
    path = run_dir(repo) / "state.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=1), encoding="utf-8")
    tmp.replace(path)


def stop_reason(d: dict, state: dict) -> str:
    limits = d.get("limits", {})
    steps = state["steps"]
    if len(steps) >= limits.get("iterations", 25):
        return f"{len(steps)} iterations"
    stall = 0
    for s in reversed(steps):
        if s["verdict"] == "KEEP":
            break
        stall += 1
    if stall >= limits.get("stall", 8):
        return f"{stall} steps without improvement"
    hours = (time.time() - state["started"]) / 3600
    return f"{hours:.1f} hours" if hours >= limits.get("hours", 8) else ""


def cmd_start(args: argparse.Namespace) -> int:
    repo = Repo()
    values = dict(v.split("=", 1) for v in args.set)
    d = load_definition(args.definition, values)
    dirty = repo.changed()
    if dirty:
        raise Problem(f"commit or remove these first: {', '.join(dirty[:5])}")
    folder = run_dir(repo)
    if (folder / "state.json").exists():
        earlier = folder.rename(folder.with_name(f"{folder.name}.{int(time.time())}"))
        print(f"the earlier run on this branch, with its saved attempts, is now in {earlier}")
    folder.mkdir(parents=True)
    now, failed, artifacts = measure(d, repo.root, folder / "0.log", None)
    rebuilt = repo.changed()
    if rebuilt:
        repo.undo(rebuilt, folder / "0")
        print("note: the build changes tracked files even without an edit: " + ", ".join(rebuilt[:5]))
    save_state(repo, {"definition": args.definition, "values": values, "started": time.time(), "first": now,
                      "best": now, "artifacts": artifacts, "steps": [], "failed_at_start": failed})
    print(f"goal: {d['goal']}\nstart: {json.dumps(now)}")
    if failed:
        print("checks that already fail, and must pass for a step to be kept: " + "; ".join(failed))
    if reached(d["metric"], now) and not failed:
        print("DONE: the goal is already reached")
    return KEEP


def cmd_step(args: argparse.Namespace) -> int:
    repo = Repo()
    state = load_state(repo)
    d = load_definition(state["definition"], state["values"])
    reason = stop_reason(d, state)
    if reason:
        print(f"STOP: {reason}. Write the report.")
        return STOP
    paths = repo.changed()
    if not paths:
        raise Problem("nothing changed since the last step")
    outside = [p for p in paths if not in_scope(p, d["scope"])]
    if outside:
        raise Problem("outside the scope of this loop (undo these): " + ", ".join(outside[:8]))
    number = len(state["steps"]) + 1
    folder = run_dir(repo)
    try:
        now, failed, artifacts = measure(d, repo.root, folder / f"{number}.log", state["artifacts"])
    except Problem as exc:
        state["steps"].append({"what": args.message, "verdict": "PROBLEM", "why": str(exc), "values": {}})
        save_state(repo, state)
        raise
    keep, why = judge(d["metric"], state["best"], now, failed)
    paths = repo.changed()  # the build may have written tracked artifacts
    outside = [p for p in paths if not in_scope(p, d["scope"])]
    if keep and outside:
        keep, why = False, "the build wrote outside the scope: " + ", ".join(outside[:5])
    step = {"what": args.message, "verdict": "KEEP" if keep else "REVERT", "why": why, "values": now}
    if keep:
        step["commit"] = repo.commit(paths, f"{args.message}\n\nLoop {state['definition']}, step {number}: {why}")
        state["best"], state["artifacts"] = now, artifacts
    else:
        repo.undo(paths, folder / str(number))
    state["steps"].append(step)
    save_state(repo, state)
    print(f"{step['verdict']} (step {number}): {why}\nnow: {json.dumps(now)}\nbest: {json.dumps(state['best'])}")
    if not keep:
        print(f"the attempt is saved in {folder / str(number)}")
    if keep and reached(d["metric"], now):
        print("DONE: goal reached. Write the report.")
        return KEEP
    reason = stop_reason(d, state)
    if reason:
        print(f"STOP: {reason}. Write the report.")
        return STOP
    return KEEP if keep else REVERT


def cmd_report(_: argparse.Namespace) -> int:
    repo = Repo()
    state = load_state(repo)
    ids = list(state["first"])
    print(f"Loop `{state['definition']}` {json.dumps(state['values'])}\n")
    print("| Step | Change | " + " | ".join(ids) + " | Verdict |\n|" + " --- |" * (len(ids) + 3))

    def row(label: str, what: str, values: dict, verdict: str) -> None:
        cells = [f"{values[i]:g}" if i in values else "-" for i in ids]
        print(f"| {label} | {what} | " + " | ".join(cells) + f" | {verdict} |")

    row("0", "start", state["first"], "")
    for n, s in enumerate(state["steps"], 1):
        row(str(n), s["what"].splitlines()[0].replace("|", "/"), s["values"],
            f"{s['verdict']} {s.get('commit', '')}: {s['why']}".replace("|", "/").replace("\n", " "))
    row("best", "", state["best"], "")
    return 0


def cmd_list(_: argparse.Namespace) -> int:
    for path in sorted(DEFINITIONS.glob("*.toml")):
        d = tomllib.loads(path.read_text(encoding="utf-8"))
        print(f"{path.stem}: {d['goal']}\n  parameters: {', '.join(d.get('params', [])) or 'none'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("start")
    p.add_argument("definition")
    p.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    p = sub.add_parser("step")
    p.add_argument("-m", "--message", required=True)
    sub.add_parser("report")
    sub.add_parser("list")
    args = parser.parse_args(argv)
    try:
        return {"start": cmd_start, "step": cmd_step, "report": cmd_report, "list": cmd_list}[args.cmd](args)
    except Problem as exc:
        print(f"PROBLEM: {exc}", file=sys.stderr)
        return PROBLEM


if __name__ == "__main__":
    raise SystemExit(main())
