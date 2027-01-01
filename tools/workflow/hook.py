#!/usr/bin/env python3
"""Workflow hooks of this repository (wired in .claude/settings.json and .agents/hooks.json).

    hook.py [--client claude|agy] pretool        PreToolUse: stop a command that repeats a known mistake
    hook.py [--client claude|agy] session-start  SessionStart: running jobs, stale build, retro due
    hook.py [--client claude|agy] stop           Stop: ask once for a reflection when the session had friction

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


AGY_KEYS = ("conversationId", "toolCall", "transcriptPath", "hookEventName", "terminationReason")


def _is_agy(data: dict, client: str | None) -> bool:
    if client is not None:
        return client == "agy"
    return any(k in data for k in AGY_KEYS)


def deny_reason(command: str, cwd: str | None) -> str:
    from lessons import GUARD_TAG, current_branch, lacks_main, load, remote_branch_absent, violations

    lessons, _ = load()
    found = violations(command, lessons, cwd, lambda where: current_branch(where, ROOT),
                       lambda where, commit: lacks_main(where, commit, ROOT),
                       lambda where, branch: remote_branch_absent(where, branch, ROOT))
    return "\n".join(f"{GUARD_TAG}{lesson.id}] {lesson.guard.message}\n  in: {part}" for lesson, part in found)


def pretool(data: dict, client: str | None = None) -> None:
    agy = _is_agy(data, client)
    if agy:
        command = ((data.get("toolCall") or {}).get("args") or {}).get("CommandLine", "")
    else:
        command = (data.get("tool_input") or {}).get("command", "")
    reason = deny_reason(command, data.get("cwd"))
    if agy:
        print(json.dumps({"decision": "deny", "reason": reason} if reason else {"decision": "allow"}))
    elif reason:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny",
            "permissionDecisionReason": reason}}))


def session_start(data: dict, client: str | None = None) -> None:
    from retro import _read, _write, due_reason
    from status import attention

    agy = _is_agy(data, client)
    sid = data.get("conversationId") or data.get("session_id") or "none"
    name = f"session-{sid}.json"
    path = Path(data.get("transcriptPath") or data.get("transcript_path") or "/nonexistent")
    if not _read(name):
        _write(name, {"offset": path.stat().st_size if path.is_file() else 0})
    lines = attention()
    reason = due_reason()
    if reason:
        lines.append(f"Workflow retro is due ({reason}). Do the owner's request first; when the session has "
                     "changed the repository, the Stop hook will ask for the `workflow-retro` skill.")
    if lines:
        msg = "Workflow state (tools/workflow/status.py shows all of it):\n" + "\n".join(f"- {x}" for x in lines)
        if agy:
            print(json.dumps({"injectSteps": [{"systemMessage": {"systemMessage": msg}}]}))
        else:
            print(msg)
    elif agy:
        print("{}")


def friction(path: Path, offset: int) -> tuple[int, dict[str, int], bool]:
    """(points, signals, changed the repository) since a byte offset of the transcript."""
    from lessons import load
    from retro import lesson_hits
    from transcripts import GUARD_ID_RE, events

    lessons, _ = load()
    points, changed = 0, False
    signals: dict[str, int] = {}

    def add(name: str, value: int) -> None:
        nonlocal points
        signals[name] = signals.get(name, 0) + 1
        points += value

    for ev in events(path, offset):
        if ev.kind == "command":
            changed = changed or bool(re.search(r"\bgit\b.{0,80}\b(commit|merge)\b|\bgh\s+pr\s+merge\b", ev.text))
        elif ev.kind == "edit":
            changed = changed or "iron-skies" in ev.text
        elif ev.kind == "tool" and ev.text == "swarm":
            changed = True
        elif ev.kind == "error":
            guard_match = GUARD_ID_RE.search(ev.text)
            if guard_match:
                add("guard " + guard_match.group(1), 1)
            else:
                hits = lesson_hits("error", ev.text, lessons)
                add("lesson " + hits[0] if hits else "tool error", 1)
        elif ev.kind == "owner":
            for hit in lesson_hits("owner", ev.text, lessons):
                add("owner message: " + hit, REFLECT_AT)
    return points, signals, changed


def merged_pr_shas(path: Path, offset: int) -> list[str]:
    """40-char head SHAs from successful `gh pr merge` commands targeting this repository since offset."""
    from shellscan import scan
    from transcripts import events

    other_repo = re.compile(r" (-R|--repo)[ =](?!(?:\S*/)?iron-skies(?:\.git)?(?: |$))")
    match_head = re.compile(r" --match-head-commit[ =]([0-9a-f]{40})\b")
    shas: list[str] = []
    pending: str | None = None
    for ev in events(path, offset):
        if ev.kind == "command":
            if pending:
                shas.append(pending)
                pending = None
            for cmd in scan(ev.text):
                if cmd.remote or not cmd.text.startswith("gh pr merge "):
                    continue
                if re.search(r" (--help|-h|--disable-auto)( |$)", cmd.text) or other_repo.search(cmd.text):
                    continue
                if m := match_head.search(cmd.text):
                    pending = m.group(1)
        elif ev.kind == "error" and pending:
            pending = None
    if pending:
        shas.append(pending)
    return list(dict.fromkeys(shas))


def swarm_call_count(path: Path, offset: int) -> int:
    """Count of swarm tool invocations since offset (workers may merge PRs into origin/main)."""
    from transcripts import events

    return sum(1 for ev in events(path, offset) if ev.kind == "tool" and ev.text == "swarm")


def used_swarm(path: Path, offset: int) -> bool:
    """True when the session invoked the swarm tool (workers may have merged PRs into origin/main)."""
    return swarm_call_count(path, offset) > 0


def checkout_merge_issues(shas: list[str], checkout: Path | None = None, check_remote: bool = True) -> list[str]:
    """Problems left in the owner's checkout after merging PR commit(s) into main; empty when rebuilt."""
    import subprocess
    from status import main_checkout, owner_checkout_issues, remote_main_issues

    main = checkout or main_checkout()
    issues: list[str] = []
    for sha in shas:
        exists = subprocess.run(["git", "-C", str(main), "cat-file", "-e", f"{sha}^{{commit}}"],
                                capture_output=True)
        if exists.returncode != 0:
            continue
        anc = subprocess.run(["git", "-C", str(main), "merge-base", "--is-ancestor", sha, "HEAD"],
                             capture_output=True)
        if anc.returncode != 0:
            issues.append(f"HEAD does not include merged commit {sha[:9]}")
    issues += owner_checkout_issues(main)
    if check_remote:
        for issue in remote_main_issues(main):
            if issue not in issues:
                issues.append(issue)
    return issues


def stop(data: dict, client: str | None = None) -> None:
    from retro import _read, _write, due_reason

    agy = _is_agy(data, client)

    def allow_stop() -> None:
        if agy:
            print("{}")

    if os.environ.get("IRON_SKIES_NO_REFLECT"):
        allow_stop()
        return
    if agy:
        if (data.get("continuationActive")
                or data.get("fullyIdle") is False
                or data.get("terminationReason") not in (None, "", "NO_TOOL_CALL")):
            allow_stop()
            return
    elif data.get("stop_hook_active") or data.get("background_tasks"):
        return
    path = Path(data.get("transcriptPath") or data.get("transcript_path") or "/nonexistent")
    if not path.is_file():
        allow_stop()
        return
    sid = data.get("conversationId") or data.get("session_id") or "none"
    name = f"session-{sid}.json"
    state = _read(name)
    size = path.stat().st_size
    offset = state.get("offset", max(0, size - FIRST_READ_LIMIT))
    points, signals, changed = friction(path, offset)
    if not changed:
        allow_stop()
        return
    reason = ""
    shas = merged_pr_shas(path, offset)
    swarm_n = swarm_call_count(path, offset)
    batch_key = json.dumps({"shas": shas, "swarm": swarm_n}, sort_keys=True)
    if (shas or swarm_n) and state.get("rebuild_asked_key") != batch_key:
        if issues := checkout_merge_issues(shas):
            state["rebuild_asked_key"] = batch_key
            who = "This session merged a PR into main" if shas else "This swarm session finished"
            reason = (
                f"{who}, but the owner's checkout is not rebuilt ({'; '.join(issues)}). "
                "If it is clean on main, pull, rebuild, reimport (`AGENTS.md`), and verify with "
                "`python3 tools/workflow/status.py --remote`; if another active session owns a branch there, "
                "leave it untouched and state its exact branch, HEAD, and rebuild status before finishing.")
    if not reason and points >= REFLECT_AT:
        listed = ", ".join(f"{k} x{n}" for k, n in sorted(signals.items(), key=lambda kv: -kv[1]))
        state["offset"] = size
        reason = (
            f"Automatic reflection (once per batch of friction). Signals since the last one: {listed}. "
            "For each cause that could come back and that no lesson covers yet, run `python3 tools/workflow/retro.py "
            "note --lesson <id|new> --what '<cause, no private data>' --fix '<smallest change that prevents it>'`. "
            "If this work has an open branch, put a subsystem lesson into the matching docs/wiki page there instead. "
            "Skip one-off slips. If the last report did not say what is merged, rebuilt and still running, say it now. "
            "Do not repeat the report; answer with one line.")
    elif not reason and not state.get("retro_asked"):
        due = due_reason()
        if due:
            state["retro_asked"] = True
            reason = (f"The workflow retro is due ({due}) and the owner's request is finished. Run the "
                      "`workflow-retro` skill now, in a subagent when one is available, and report its result in "
                      "at most five lines. If the owner is waiting for an answer from you, skip it.")
    if reason:
        _write(name, state)
        print(json.dumps({"decision": "continue" if agy else "block", "reason": reason}))
    else:
        allow_stop()


def main(argv: list[str]) -> int:
    client: str | None = None
    args = list(argv)
    if len(args) >= 2 and args[0] == "--client":
        client, args = args[1], args[2:]
    mode = args[0] if args else ""
    if mode == "pretool" and len(args) == 3 and args[1] == "--command":
        reason = deny_reason(args[2], os.getcwd())
        print(reason or "allowed")
        return 1 if reason else 0
    handler = {"pretool": pretool, "session-start": session_start, "stop": stop}.get(mode)
    if handler is None or client not in (None, "claude", "agy"):
        print(__doc__, file=sys.stderr)
        return 1
    try:
        handler(json.load(sys.stdin), client)
    except Exception as exc:  # noqa: BLE001 - see the module docstring
        print(f"workflow hook {mode}: {exc!r}", file=sys.stderr)
        if client == "agy":
            print(json.dumps({"decision": "allow"}) if mode == "pretool" else "{}")
            return 0
        return 1  # non-blocking error: shown as a notice, the session goes on
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
