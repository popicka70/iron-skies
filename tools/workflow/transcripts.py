"""Read Claude Code session transcripts as a stream of workflow events.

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
                 "Stop hook feedback", "Caveat:", "Base directory for this skill")
    return "" if text.startswith(generated) else text


def events(path: Path, offset: int = 0) -> Iterator[Event]:
    """Events of one transcript, from a byte offset on."""
    session = path.parent.parent.name if path.parent.name == "subagents" else path.stem
    is_sub = path.parent.name == "subagents"
    with path.open("rb") as fh:
        if offset:
            fh.seek(offset)
        for raw in fh:
            if len(raw) > MAX_LINE or b'"message"' not in raw:
                continue
            try:
                row = json.loads(raw)
            except ValueError:
                continue
            message = row.get("message")
            if not isinstance(message, dict):
                continue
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


def all_transcripts(project: Path) -> list[Path]:
    """Transcripts of the main checkout and of every worktree of it, with their subagents."""
    root = transcript_dir(project)
    folders = [root] + sorted(root.parent.glob(root.name + "-wt-*")) if root.parent.is_dir() else []
    return [p for d in folders if d.is_dir() for p in sorted(d.rglob("*.jsonl"))]
