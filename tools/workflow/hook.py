#!/usr/bin/env python3
"""Claude Code hooks of this repository (wired in .claude/settings.json).

    hook.py pretool        PreToolUse/Bash: stop a command that repeats a known mistake
    hook.py session-start  SessionStart: running jobs, stale build, retro due
    hook.py stop           Stop: ask once for a reflection when the session had friction

Every failure of the hook itself lets the session continue: a broken guard must not block work.
Any other agent can test a command with: hook.py pretool --command '<bash>'
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(__file__).resolve().parents[2]
REFLECT_AT = 3  # friction points
FIRST_READ_LIMIT = 20_000_000


def deny_reason(command: str, cwd: str | None) -> str:
    from lessons import GUARD_TAG, current_branch, load, violations

    lessons, _ = load()
    found = violations(command, lessons, cwd, lambda where: current_branch(where, ROOT))
    return "\n".join(f"{GUARD_TAG}{lesson.id}] {lesson.guard.message}\n  in: {part}" for lesson, part in found)


def pretool(data: dict) -> None:
    reason = deny_reason((data.get("tool_input") or {}).get("command", ""), data.get("cwd"))
    if reason:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny",
            "permissionDecisionReason": reason}}))


def session_start(data: dict) -> None:
    from retro import _read, _write, due_reason
    from status import attention

    name = f"session-{data.get('session_id', 'none')}.json"
    path = Path(data.get("transcript_path") or "/nonexistent")
    if not _read(name):
        _write(name, {"offset": path.stat().st_size if path.is_file() else 0})
    lines = attention()
    reason = due_reason()
    if reason:
        lines.append(f"Workflow retro is due ({reason}). Do the owner's request first; when the session has "
                     "changed the repository, the Stop hook will ask for the `workflow-retro` skill.")
    if lines:
        print("Workflow state (tools/workflow/status.py shows all of it):")
        print("\n".join(f"- {x}" for x in lines))


def friction(path: Path, offset: int) -> tuple[int, dict[str, int], bool]:
    """(points, signals, changed the repository) since a byte offset of the transcript."""
    from lessons import GUARD_TAG, load
    from retro import lesson_hits
    from transcripts import events

    lessons, _ = load()
    points, changed = 0, False
    signals: dict[str, int] = {}

    def add(name: str, value: int) -> None:
        nonlocal points
        signals[name] = signals.get(name, 0) + 1
        points += value

    for ev in events(path, offset):
        if ev.kind == "command":
            changed = changed or bool(re.search(r"\bgit\b.{0,80}\b(commit|merge)\b", ev.text))
        elif ev.kind == "edit":
            changed = changed or "iron-skies" in ev.text
        elif ev.kind == "error":
            if GUARD_TAG in ev.text:
                add("guard " + ev.text.split(GUARD_TAG, 1)[1].split("]", 1)[0], 1)
            else:
                hits = lesson_hits("error", ev.text, lessons)
                add("lesson " + hits[0] if hits else "tool error", 1)
        elif ev.kind == "owner":
            for hit in lesson_hits("owner", ev.text, lessons):
                add("owner message: " + hit, REFLECT_AT)
    return points, signals, changed


def stop(data: dict) -> None:
    from retro import _read, _write, due_reason

    if data.get("stop_hook_active") or data.get("background_tasks") or os.environ.get("IRON_SKIES_NO_REFLECT"):
        return
    path = Path(data.get("transcript_path") or "/nonexistent")
    if not path.is_file():
        return
    name = f"session-{data.get('session_id', 'none')}.json"
    state = _read(name)
    size = path.stat().st_size
    points, signals, changed = friction(path, state.get("offset", max(0, size - FIRST_READ_LIMIT)))
    if not changed:
        return
    reason = ""
    if points >= REFLECT_AT:
        listed = ", ".join(f"{k} x{n}" for k, n in sorted(signals.items(), key=lambda kv: -kv[1]))
        state["offset"] = size
        reason = (
            f"Automatic reflection (once per batch of friction). Signals since the last one: {listed}. "
            "For each cause that could come back and that no lesson covers yet, run `python3 tools/workflow/retro.py "
            "note --lesson <id|new> --what '<cause, no private data>' --fix '<smallest change that prevents it>'`. "
            "If this work has an open branch, put a subsystem lesson into the matching docs/wiki page there instead. "
            "Skip one-off slips. If the last report did not say what is merged, rebuilt and still running, say it now. "
            "Do not repeat the report; answer with one line.")
    elif not state.get("retro_asked"):
        due = due_reason()
        if due:
            state["retro_asked"] = True
            reason = (f"The workflow retro is due ({due}) and the owner's request is finished. Run the "
                      "`workflow-retro` skill now, in a subagent when one is available, and report its result in "
                      "at most five lines. If the owner is waiting for an answer from you, skip it.")
    if reason:
        _write(name, state)
        print(json.dumps({"decision": "block", "reason": reason}))


def main(argv: list[str]) -> int:
    mode = argv[0] if argv else ""
    if mode == "pretool" and len(argv) == 3 and argv[1] == "--command":
        reason = deny_reason(argv[2], os.getcwd())
        print(reason or "allowed")
        return 1 if reason else 0
    handler = {"pretool": pretool, "session-start": session_start, "stop": stop}.get(mode)
    if handler is None:
        print(__doc__, file=sys.stderr)
        return 1
    try:
        handler(json.load(sys.stdin))
    except Exception as exc:  # noqa: BLE001 - see the module docstring
        print(f"workflow hook {mode}: {exc!r}", file=sys.stderr)
        return 1  # non-blocking error: shown as a notice, the session goes on
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
