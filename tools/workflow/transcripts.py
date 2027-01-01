"""Read Claude Code and Antigravity session transcripts as a stream of workflow events.

Transcripts stay on this machine. Callers may count them and print them locally, but must not
write their text into the repository, which is public.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
from typing import Iterator

STATE_DIR = Path(os.environ.get("IRON_SKIES_WORKFLOW_STATE",
                                Path.home() / ".cache" / "iron-skies" / "workflow"))
MAX_LINE = 4_000_000
HEADER_PEEK = 65_536
AGY_PRODUCTS = ("antigravity", "antigravity-cli", "antigravity-ide")
AGY_EDIT_TOOLS = ("edit_file", "write_file", "replace_file_content",
                  "multi_replace_file_content", "write_to_file")
GUARD_TAG = "[workflow-guard:"
GUARD_ID_RE = re.compile(r"\[(?:workflow|[a-z0-9]+)-guard:([a-z0-9-]+)\]")
GUARD_DENY_RE = re.compile(r"^(?:[^\n]{0,120})?\[(?:workflow|[a-z0-9]+)-guard:[a-z0-9-]+\]")
AGY_EXIT_FAIL_RE = re.compile(r"^Command exited with code [1-9]\d*\.")
AGY_BG_RESULT_RE = re.compile(
    r'Task id "[^"]+" finished with result:\n(.*?)(?:</SYSTEM_MESSAGE>|$)',
    re.S,
)
AGY_WRAPPER_PREFIXES = (
    "Created At:",
    "Completed At:",
    "Duration:",
    "The tool's output was truncated",
    "Here is a preview",
)
TRUNC_RE = re.compile(r"\n<truncated \d+ bytes>$")


@dataclass
class Event:
    kind: str  # "command", "edit", "tool", "error", "owner"
    text: str  # command, file path, tool name, error text or owner message
    when: str  # ISO time, may be empty
    session: str


def transcript_dir(project: Path) -> Path:
    """Folder where Claude Code keeps the transcripts of the main checkout."""
    base = Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude"))
    return base / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(project))


def antigravity_dirs() -> list[Path]:
    """Folders where Antigravity keeps conversation transcripts."""
    base = Path(os.environ.get("ANTIGRAVITY_CONFIG_DIR", Path.home() / ".gemini"))
    return [d for name in AGY_PRODUCTS if (d := base / name / "brain").is_dir()]


def _session_id(path: Path) -> str:
    if path.parent.name == "subagents":
        return path.parent.parent.name
    if path.name == "transcript.jsonl" and path.parent.name == "logs" and len(path.parents) >= 3:
        return path.parents[2].name
    return path.stem


def is_subagent(path: Path) -> bool:
    """True for nested subagent/worker transcripts that should not count as top-level sessions."""
    if path.parent.name == "subagents":
        return True
    if path.name == "transcript.jsonl" and path.parent.name == "logs":
        try:
            with path.open("rb") as fh:
                for _ in range(3):
                    raw = fh.readline(HEADER_PEEK)
                    if not raw:
                        break
                    if b'"USER_INPUT"' in raw:
                        return False
            return True
        except OSError:
            return False
    return False


def _text(content: object) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(b.get("text", "") for b in content if isinstance(b, dict))
    return ""


def _owner_text(text: str) -> str:
    """The owner's own words: without reminders, pasted blocks and generated messages."""
    text = re.sub(r"<(system-reminder|pasted_content|task-notification|agent-message)\b.*?</\1[^>]*>",
                  "", text, flags=re.S).strip()
    generated = ("<", "This session is being continued", "[Request interrupted", "[SYSTEM NOTIFICATION",
                 "Stop hook feedback", "Caveat:", "Base directory for this skill",
                 "Background (from the session")
    return "" if text.startswith(generated) else text


def _agy_str(value: object) -> str:
    """Decode Antigravity transcript tool_call args (JSON-quoted, possibly truncated)."""
    if not isinstance(value, str):
        return ""
    if not value.startswith('"'):
        return value
    raw = TRUNC_RE.sub("", value)
    if len(raw) >= 2 and raw[-1] == '"':
        try:
            decoded = json.loads(raw)
            if isinstance(decoded, str):
                return decoded
        except ValueError:
            pass
    # Truncated JSON string literal: trim any incomplete escape sequence and close the quote.
    body = re.sub(r"\\u[0-9a-fA-F]{0,3}$", "", raw[1:])
    if (len(body) - len(body.rstrip("\\"))) % 2 == 1:
        body = body[:-1]
    try:
        decoded = json.loads('"' + body + '"')
        if isinstance(decoded, str):
            return decoded
    except ValueError:
        pass
    return value


def _agy_owner_text(content: str) -> str:
    """Extract the human request from an Antigravity USER_INPUT step, skipping worker briefs."""
    match = re.search(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", content, flags=re.S)
    body = match.group(1) if match else re.sub(
        r"<(ADDITIONAL_METADATA|USER_SETTINGS_CHANGE)\b.*?</\1[^>]*>", "", content, flags=re.S).strip()
    if "You are a worker" in body[:300]:
        return ""
    return _owner_text(body)


def _strip_agy_header(content: str) -> str:
    """Drop leading Created At / Completed At timestamps from Antigravity tool outputs."""
    lines = content.splitlines()
    while lines and lines[0].startswith(("Created At:", "Completed At:")):
        lines.pop(0)
    return "\n".join(lines).strip()


def _agy_leading_exit_fail(content: str) -> str:
    """Return text starting at a leading non-zero `Command exited with code N.` header, else empty."""
    lines = content.splitlines()
    i = 0
    while i < len(lines):
        s = lines[i].strip()
        if not s or s.startswith(AGY_WRAPPER_PREFIXES):
            i += 1
            continue
        break
    if i < len(lines) and AGY_EXIT_FAIL_RE.match(lines[i].strip()):
        return "\n".join(lines[i:]).strip()
    return ""


def _agy_events(row: dict, session: str) -> Iterator[Event]:
    kind = row.get("type")
    when = row.get("created_at", "")
    if kind == "PLANNER_RESPONSE":
        for call in row.get("tool_calls") or []:
            if not isinstance(call, dict):
                continue
            name = call.get("name", "")
            args = call.get("args") or {}
            if name == "run_command":
                yield Event("command", _agy_str(args.get("CommandLine")), when, session)
            elif name in AGY_EDIT_TOOLS:
                yield Event("edit", _agy_str(args.get("Path") or args.get("TargetFile")), when, session)
            elif name:
                yield Event("tool", name, when, session)
    elif kind == "GENERIC":
        content = row.get("content") if isinstance(row.get("content"), str) else ""
        err = row.get("error") if isinstance(row.get("error"), str) else ""
        if row.get("status") in ("ERROR", "INVALID") or err:
            yield Event("error", err or _strip_agy_header(content), when, session)
        elif row.get("exit_code") not in (None, 0):
            yield Event("error", _strip_agy_header(content), when, session)
        elif row.get("exit_code") is None:
            stripped = _strip_agy_header(content)
            if not stripped.startswith("Showing lines "):
                if GUARD_DENY_RE.match(stripped):
                    yield Event("error", stripped, when, session)
                elif fail := _agy_leading_exit_fail(stripped):
                    yield Event("error", fail, when, session)
    elif kind == "SYSTEM_MESSAGE":
        content = row.get("content") if isinstance(row.get("content"), str) else ""
        if match := AGY_BG_RESULT_RE.search(content):
            if fail := _agy_leading_exit_fail(match.group(1)):
                yield Event("error", fail, when, session)
    elif kind == "USER_INPUT" and row.get("source") == "USER_EXPLICIT":
        said = _agy_owner_text(row.get("content") if isinstance(row.get("content"), str) else "")
        if said:
            yield Event("owner", said, when, session)


def events(path: Path, offset: int = 0) -> Iterator[Event]:
    """Events of one transcript (Claude Code or Antigravity), from a byte offset on."""
    session = _session_id(path)
    is_sub = path.parent.name == "subagents"
    with path.open("rb") as fh:
        if offset:
            fh.seek(offset)
        for raw in fh:
            if len(raw) > MAX_LINE:
                continue
            is_claude = b'"message"' in raw
            if not is_claude and b'"type"' not in raw:
                continue
            try:
                row = json.loads(raw)
            except ValueError:
                continue
            message = row.get("message")
            if isinstance(message, dict):
                when, content = row.get("timestamp", ""), message.get("content")
                if row.get("type") == "assistant" and isinstance(content, list):
                    for block in content:
                        if not isinstance(block, dict) or block.get("type") != "tool_use":
                            continue
                        data = block.get("input") or {}
                        if block["name"] == "Bash":
                            yield Event("command", data.get("command", ""), when, session)
                        elif block["name"] in ("Edit", "Write", "NotebookEdit"):
                            yield Event("edit", data.get("file_path", ""), when, session)
                        else:
                            yield Event("tool", block["name"], when, session)
                elif row.get("type") == "user":
                    blocks = content if isinstance(content, list) else []
                    for block in blocks:
                        if isinstance(block, dict) and block.get("type") == "tool_result" and block.get("is_error"):
                            yield Event("error", _text(block.get("content")), when, session)
                    if row.get("isMeta") or is_sub or row.get("isCompactSummary"):
                        continue
                    if isinstance(content, str):
                        said = content
                    else:
                        said = "\n".join(b.get("text", "") for b in blocks
                                         if isinstance(b, dict) and b.get("type") == "text")
                    said = _owner_text(said)
                    if said:
                        yield Event("owner", said, when, session)
            elif row.get("type") in ("PLANNER_RESPONSE", "GENERIC", "SYSTEM_MESSAGE", "USER_INPUT"):
                yield from _agy_events(row, session)


def _matches_project(path: Path, pattern: re.Pattern[str]) -> bool:
    try:
        with path.open("rb") as fh:
            head = fh.read(HEADER_PEEK).decode("utf-8", errors="ignore")
        return bool(pattern.search(head))
    except OSError:
        return False


def all_transcripts(project: Path, since_mtime: float = 0.0) -> list[Path]:
    """Transcripts of the main checkout and every worktree (Claude Code and Antigravity)."""
    found: list[Path] = []
    root = transcript_dir(project)
    # Lanes live in <main>-wt/, sessions started from the desktop app in <main>/.claude/worktrees/.
    folders = [root, *(d for kind in ("-wt-*", "--claude-worktrees-*")
                       for d in sorted(root.parent.glob(root.name + kind)))]
    for folder in folders:
        if not folder.is_dir():
            continue
        for path in sorted(folder.rglob("*.jsonl")):
            try:
                if since_mtime and path.stat().st_mtime <= since_mtime:
                    continue
            except OSError:
                continue
            found.append(path)
    boundary = r"""(?=$|[/"'\\\s),;:\]}`]|\.(?![A-Za-z0-9_-]))"""
    pat = re.compile(
        r"(?:"
        + re.escape(str(project)) + r"(?:-wt)?" + boundary
        + r"|/worktrees/[A-Za-z0-9._-]+/[^/\"'\\\s]+-" + re.escape(project.name) + boundary
        + r")"
    )
    for brain in antigravity_dirs():
        for path in sorted(brain.glob("*/.system_generated/logs/transcript.jsonl")):
            try:
                if since_mtime and path.stat().st_mtime <= since_mtime:
                    continue
            except OSError:
                continue
            if _matches_project(path, pat):
                found.append(path)
    return found
