"""Load the lessons ledger (lessons.toml) and match its guard rules against commands."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
import subprocess
import tomllib
from typing import Callable

from shellscan import Command, scan

LEDGER = Path(__file__).with_name("lessons.toml")
STAGES = ("doc", "tool", "guard", "gate")
CONDITIONS = ("wait-loop", "pipe-then-chain", "on-main", "timeout-before-lock")
GUARD_TAG = "[workflow-guard:"


@dataclass
class Guard:
    match: re.Pattern[str]
    message: str
    unless: re.Pattern[str] | None = None
    when: str = ""  # "" or one of CONDITIONS
    unless_env_abs: str = ""  # passes when this variable holds an absolute path
    local_only: bool = False
    block: list[str] = field(default_factory=list)
    allow: list[str] = field(default_factory=list)


@dataclass
class Lesson:
    id: str
    title: str
    stage: str
    since: str
    fix: str
    detect: dict[str, re.Pattern[str]]
    guard: Guard | None


def load(path: Path = LEDGER) -> tuple[list[Lesson], list[dict]]:
    """Return (lessons, retired entries). Raises ValueError/KeyError on a malformed ledger."""
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    lessons = []
    for raw in data.get("lesson", []):
        g = raw.get("guard")
        guard = None
        if g:
            guard = Guard(
                match=re.compile(g["match"]), message=" ".join(g["message"].split()),
                unless=re.compile(g["unless"]) if g.get("unless") else None,
                when=g.get("when", ""), unless_env_abs=g.get("unless_env_abs", ""),
                local_only=g.get("local_only", False),
                block=g.get("block", []), allow=g.get("allow", []))
        lessons.append(Lesson(
            id=raw["id"], title=raw["title"], stage=raw["stage"], since=str(raw["since"]),
            fix=raw["fix"], guard=guard,
            detect={k: re.compile(v, re.I | re.M) for k, v in raw.get("detect", {}).items()}))
    return lessons, data.get("retired", [])


def current_branch(cwd: str | None, project: Path) -> str | None:
    """Branch of cwd when it belongs to the same repository as project, else None."""
    def git(where: str, *args: str) -> str | None:
        p = subprocess.run(["git", "-C", where, *args], capture_output=True, text=True, timeout=5)
        return p.stdout.strip() if p.returncode == 0 else None

    if not cwd or not Path(cwd).is_dir():
        return None
    common = ("rev-parse", "--path-format=absolute", "--git-common-dir")
    mine = git(cwd, *common)
    if mine is None or mine != git(str(project), *common):
        return None
    return git(cwd, "branch", "--show-current")


def _hits(guard: Guard, cmd: Command, branch_of: Callable[[str | None], str | None] | None) -> bool:
    text = cmd.text
    if not guard.match.search(text) or (guard.unless and guard.unless.search(text)):
        return False
    if guard.local_only and cmd.remote:
        return False
    if guard.unless_env_abs:
        value = cmd.env.get(guard.unless_env_abs, "")
        if value.startswith(("/", "~", "$")):  # a leading variable is assumed to be absolute
            return False
    if guard.when == "wait-loop":
        return cmd.in_wait_loop
    if guard.when == "pipe-then-chain":
        return cmd.pipe_then_chain
    if guard.when == "timeout-before-lock":  # flock -n and -w limit the wait on their own
        return bool(re.search(r"\btimeout\b.*\bflock\b(?!.* -(?:n|w|-nonblock|-wait|-timeout)\b)", cmd.limits))
    if guard.when == "on-main":
        where = cmd.cwd
        m = re.match(r"git -C (\S+)", text)
        if m:
            where = m.group(1)
        return branch_of is not None and not cmd.remote and branch_of(where) == "main"
    return True


def violations(command: str, lessons: list[Lesson], cwd: str | None = None,
               branch_of: Callable[[str | None], str | None] | None = None) -> list[tuple[Lesson, str]]:
    """Lessons whose guard rule the command breaks, each once, with the offending part."""
    found: dict[str, tuple[Lesson, str]] = {}
    for cmd in scan(command, cwd):
        for lesson in lessons:
            if lesson.guard and lesson.id not in found and _hits(lesson.guard, cmd, branch_of):
                found[lesson.id] = (lesson, cmd.text[:160])
    return list(found.values())
