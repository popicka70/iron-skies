#!/usr/bin/env python3
"""Measure how well the agent workflow works, and what hinders it.

    retro.py report [--days 14]     lessons before/after their fix, new error groups, gate health, notes
    retro.py note --lesson <id|new> --what "..." --fix "..."   keep an observation for the next retro
    retro.py due                    say whether a retro is due (exit 0 when it is)
    retro.py begin                  claim the retro (one session at a time)
    retro.py finish                 write tools/workflow/scorecard.json and close the retro
    retro.py check                  validate the ledger; a lesson may only leave it through [[retired]]

`report` prints transcript details on this machine only. scorecard.json holds counts, never text.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import platform
import re
import statistics
import subprocess
import sys
import tomllib

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lessons import CONDITIONS, LEDGER, STAGES, Lesson, load, violations  # noqa: E402
from transcripts import GUARD_ID_RE, STATE_DIR, all_transcripts, antigravity_dirs, events, is_subagent  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SCORECARD = Path(__file__).with_name("scorecard.json")
BASELINE_DAYS = 28
MIN_COMMANDS = 400  # fewer Bash calls after the fix say nothing yet
DUE_DAYS, DUE_SESSIONS, DUE_NOTES = 7, 8, 8
CLAIM_HOURS = 6
KEEP_REVIEWS = 26
OWNER_SHOWN, OWNER_CHARS = 40, 160
DOTNET_FAILED = r"^\s+Failed ([\w.]+)"
FAILED_TEST = {"unittest": DOTNET_FAILED, "timing": DOTNET_FAILED, "python": r"^(?:FAIL|ERROR): \w+ \(([\w.]+)\)"}


def main_checkout() -> Path:
    p = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                       capture_output=True, text=True)
    return Path(p.stdout.strip()).parent if p.returncode == 0 else ROOT


def _read(name: str) -> dict:
    try:
        return json.loads((STATE_DIR / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write(name: str, data: dict) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = STATE_DIR / f".{name}.{os.getpid()}"
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    tmp.replace(STATE_DIR / name)


def read_notes() -> list[dict]:
    try:
        rows = (STATE_DIR / "notes.jsonl").read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    return [json.loads(r) for r in rows if r.strip()]


def lesson_hits(event_kind: str, text: str, lessons: list[Lesson]) -> list[str]:
    """Lessons an event is an occurrence of. A command the guard stopped arrives as an error too."""
    if event_kind == "command":
        ids = [lesson.id for lesson, _ in violations(text, lessons)]
        return ids + [x.id for x in lessons if "command" in x.detect and x.detect["command"].search(text)]
    key = {"error": "error", "owner": "user"}.get(event_kind)
    # A failed command that printed the ledger shows every detect pattern: that is not an occurrence.
    if key is None or GUARD_ID_RE.search(text) or "[lesson.detect]" in text:
        return []
    return [x.id for x in lessons if key in x.detect and x.detect[key].search(text)]


def signature(error: str) -> str:
    """Short form of an error without numbers and paths, so equal failures group together."""
    skip = ("Exit code", "Command exited with code", "Created At:", "Completed At:",
            "Command output:", "Error Message:", "Stack Trace:", "Duration:",
            "Log: file://", "The tool's output was truncated", "Here is a preview")
    lines = [s for x in error.splitlines() if (s := x.strip()) and not s.startswith(skip)]
    if not lines:
        return ""
    line = next((x for x in reversed(lines)
                 if re.search(r"error|fatal|fail(?:ed|ure)?|denied|not found|cannot|No such", x, re.I)),
                lines[-1])
    line = re.sub(r"(/[\w.@+-]+){2,}", "<path>", line)
    return re.sub(r"\b[0-9a-f]{7,}\b|\d+", "N", line)[:110]


def verdict(lesson: Lesson, before: float, after: float, commands_after: int) -> str:
    if commands_after < MIN_COMMANDS:
        return "too early"
    if after == 0:
        return "working" if before > 0 else "quiet"
    if before > 0 and after <= 0.3 * before:
        return "working"
    return "not working"


def measure(days: int) -> dict:
    """Rates before and after each fix. The day of the fix counts for neither side: it holds both."""
    lessons, _ = load()
    now = datetime.now(timezone.utc)
    since = {x.id: x.since for x in lessons}
    start = {x.id: (date.fromisoformat(x.since) - timedelta(days=BASELINE_DAYS)).isoformat() for x in lessons}
    recent = (now - timedelta(days=days)).isoformat()[:19]
    before: Counter = Counter()
    after: Counter = Counter()
    stopped: Counter = Counter()
    stopped_after: Counter = Counter()
    per_day: Counter = Counter()
    groups: dict[str, set[str]] = defaultdict(set)
    group_n: Counter = Counter()
    last_seen: dict[str, str] = {}
    unmatched: list[tuple[str, str]] = []
    totals: Counter = Counter()
    sessions: set[str] = set()
    for path in all_transcripts(main_checkout()):
        for ev in events(path):
            day = ev.when[:10]
            if ev.kind == "command":
                per_day[day] += 1
            if ev.when[:19] >= recent:
                totals[ev.kind] += 1
                sessions.add(ev.session)
            if ev.kind == "error" and (guard_match := GUARD_ID_RE.search(ev.text)):
                stopped[guard_match.group(1)] += 1
                if day > since.get(guard_match.group(1), day):
                    stopped_after[guard_match.group(1)] += 1
                continue
            hits = lesson_hits(ev.kind, ev.text, lessons)
            for lesson_id in hits:
                if day > since[lesson_id]:
                    after[lesson_id] += 1
                elif start[lesson_id] <= day < since[lesson_id]:
                    before[lesson_id] += 1
            if ev.kind == "owner" and not hits and ev.when[:19] >= recent:
                unmatched.append((day, " ".join(ev.text.split())[:OWNER_CHARS]))
            if ev.kind == "error" and not hits and ev.when[:19] >= recent:
                sig = signature(ev.text)
                if sig:
                    group_n[sig] += 1
                    groups[sig].add(ev.session)
                    last_seen[sig] = max(last_seen.get(sig, ""), day)
    rows = {}
    for x in lessons:
        n_before = sum(n for d, n in per_day.items() if start[x.id] <= d < since[x.id])
        n_after = sum(n for d, n in per_day.items() if d > since[x.id])
        # A stopped command is in the transcript as a command as well: it did not happen.
        # Lessons measured by detect.error instead of command scanning never add stopped attempts to `after`.
        done = after[x.id] if x.detect else max(0, after[x.id] - stopped_after[x.id])
        rate = lambda n, total: round(1000 * n / total, 2) if total else 0.0  # noqa: E731
        rows[x.id] = {
            "stage": x.stage, "before_per_1000": rate(before[x.id], n_before),
            "after_per_1000": rate(done, n_after), "stopped": stopped[x.id],
            "verdict": verdict(x, rate(before[x.id], n_before), rate(done, n_after), n_after)}
    return {"date": now.date().isoformat(), "days": days, "sessions": len(sessions),
            "commands": totals["command"], "errors": totals["error"], "owner_messages": totals["owner"],
            "lessons": rows, "_owner": sorted(unmatched),
            "_groups": [(n, len(groups[s]), last_seen[s], s) for s, n in group_n.most_common(15) if n > 1]}


def gate_health(days: int) -> tuple[list[tuple[str, int, int, float]], list[tuple[int, str, str]]]:
    """Per check (runs, failures, median seconds), and failing tests with count and last day."""
    cutoff = datetime.now().timestamp() - days * 86400
    runs: dict[str, list[tuple[bool, float]]] = defaultdict(list)
    failed: dict[str, list[str]] = defaultdict(list)
    main = main_checkout()
    agy_tsvs = [
        tsv
        for brain in antigravity_dirs()
        if (wt_root := brain.parent / "worktrees").is_dir()
        for tsv in wt_root.glob(f"*/*-{main.name}/build/gates/*/summary.tsv")
    ]
    for tsv in [*main.glob("build/gates/*/summary.tsv"),
                *main.glob(".claude/worktrees/*/build/gates/*/summary.tsv"),
                *(main.parent / (main.name + "-wt")).glob("*/build/gates/*/summary.tsv"),
                *agy_tsvs]:
        stamp = tsv.stat().st_mtime
        if stamp < cutoff:
            continue
        for line in tsv.read_text(encoding="utf-8", errors="replace").splitlines():
            cols = line.split("\t")
            if len(cols) < 4 or not cols[3].strip().isdigit():
                continue
            runs[cols[0]].append((cols[1] == "FAIL", float(cols[3])))
            log = tsv.with_name(f"{cols[0]}.log")
            if cols[0] in FAILED_TEST and cols[1] == "FAIL" and log.is_file():
                names = re.findall(FAILED_TEST[cols[0]], log.read_text(encoding="utf-8", errors="replace"), re.M)
                for name in set(names):
                    failed[".".join(name.split(".")[-2:])].append(date.fromtimestamp(stamp).isoformat())
    checks = sorted(((name, len(r), sum(f for f, _ in r), statistics.median(s for _, s in r))
                     for name, r in runs.items()), key=lambda row: -row[3])
    tests = sorted(((len(d), max(d), name) for name, d in failed.items()), reverse=True)
    return checks, tests


def cmd_report(args: argparse.Namespace) -> int:
    m = measure(args.days)
    print(f"Last {m['days']} days: {m['sessions']} sessions, {m['commands']} commands, "
          f"{m['errors']} tool errors, {m['owner_messages']} owner messages\n")
    print(f"{'LESSON':30s} {'STAGE':6s} {'BEFORE':>8s} {'AFTER':>8s} {'STOPPED':>8s}  VERDICT   (per 1000 commands)")
    for lesson_id, r in sorted(m["lessons"].items(), key=lambda kv: kv[1]["verdict"]):
        print(f"{lesson_id:30s} {r['stage']:6s} {r['before_per_1000']:8.2f} {r['after_per_1000']:8.2f} "
              f"{r['stopped']:8d}  {r['verdict']}")
    print("\nError groups that no lesson covers (count, sessions, last seen):")
    for n, s, last, sig in m["_groups"]:
        print(f"  {n:4d} {s:3d}  {last}  {sig}")
    print("\nNewest owner messages that no lesson matches (a defect report here means the detect rule misses it):")
    for day, text in m["_owner"][-OWNER_SHOWN:]:
        print(f"  {day}  {text}")
    print("\nGate checks (runs, failures, median seconds):")
    checks, tests = gate_health(args.days)
    for name, runs, fails, secs in checks:
        print(f"  {name:12s} {runs:4d} {fails:4d} {secs:8.0f}")
    print("\nTests that failed in a gate (count, last seen):")
    for n, last, name in tests[:12]:
        print(f"  {n:4d}  {last}  {name}")
    notes = read_notes()
    print(f"\nOpen notes: {len(notes)}")
    for note in notes:
        print(f"  [{note['lesson']}] {note['what']} -> {note['fix']}")
    return 0


def cmd_note(args: argparse.Namespace) -> int:
    known = {x.id for x in load()[0]}
    if args.lesson != "new" and args.lesson not in known:
        print(f"retro.py: unknown lesson '{args.lesson}' (use 'new' or one of: {', '.join(sorted(known))})",
              file=sys.stderr)
        return 2
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    with (STATE_DIR / "notes.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"date": date.today().isoformat(), "lesson": args.lesson,
                             "what": args.what, "fix": args.fix}) + "\n")
    print("noted")
    return 0


def _scorecard_last_ts(scorecard: Path = SCORECARD) -> float:
    """UTC midnight timestamp of the latest committed review in scorecard.json, or 0.0."""
    try:
        reviews = json.loads(scorecard.read_text(encoding="utf-8")).get("reviews") or []
        dates = [r["date"] for r in reviews if isinstance(r, dict) and isinstance(r.get("date"), str)]
        if not dates:
            return 0.0
        return datetime.fromisoformat(f"{max(dates)}T00:00:00+00:00").timestamp()
    except (OSError, ValueError):
        return 0.0


def due_reason(scorecard: Path = SCORECARD) -> str:
    """Why a retro is due now, or an empty string."""
    state = _read("retro.json")
    claim = state.get("claimed", 0)
    now = datetime.now().timestamp()
    if now - claim < CLAIM_HOURS * 3600:
        return ""
    last = state.get("finished", 0) or _scorecard_last_ts(scorecard)
    notes = len(read_notes())
    if notes >= DUE_NOTES:
        return f"{notes} open notes"
    root = all_transcripts(main_checkout(), since_mtime=last)
    fresh = [p for p in root if not is_subagent(p)]
    days = (now - last) / 86400
    if len(fresh) >= DUE_SESSIONS:
        return f"{len(fresh)} sessions since the last one"
    if days >= DUE_DAYS and fresh:
        return "no retro yet" if not last else f"{days:.0f} days since the last one"
    return ""


def cmd_due(_: argparse.Namespace) -> int:
    reason = due_reason()
    print(f"retro due: {reason}" if reason else "retro not due")
    return 0 if reason else 1


def cmd_begin(_: argparse.Namespace) -> int:
    state = _read("retro.json")
    if datetime.now().timestamp() - state.get("claimed", 0) < CLAIM_HOURS * 3600:
        print("retro.py: another session has claimed the retro", file=sys.stderr)
        return 1
    state["claimed"] = datetime.now().timestamp()
    _write("retro.json", state)
    print("claimed")
    return 0


def host_label() -> str:
    """The Linux distribution: it tells the two hosts apart and is no private detail."""
    try:
        return platform.freedesktop_os_release().get("ID", "linux")
    except OSError:
        return "linux"


def cmd_finish(args: argparse.Namespace) -> int:
    m = {k: v for k, v in measure(args.days).items() if not k.startswith("_")}
    m["host"] = host_label()
    try:
        card = json.loads(SCORECARD.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        card = {"reviews": []}
    # Each host reads its own transcripts, so a retro replaces only a review of the same day from the same host.
    card["reviews"] = [r for r in card["reviews"]
                       if any(r.get(k) != m[k] for k in ("date", "days", "host"))] + [m]
    card["reviews"] = card["reviews"][-KEEP_REVIEWS:]
    SCORECARD.write_text(json.dumps(card, indent=1) + "\n", encoding="utf-8")
    notes = STATE_DIR / "notes.jsonl"
    if notes.exists():
        notes.replace(STATE_DIR / f"notes-{datetime.now():%Y%m%d-%H%M%S}.jsonl")
    _write("retro.json", {"finished": datetime.now().timestamp()})
    shown = SCORECARD.relative_to(ROOT) if SCORECARD.is_relative_to(ROOT) else SCORECARD
    print(f"wrote {shown}; notes archived")
    return 0


def check_ledger(path: Path = LEDGER, base_ref: str = "origin/main") -> list[str]:
    """Problems in the ledger: bad rules, failing examples, lessons that disappeared."""
    try:
        lessons, retired = load(path)
    except (KeyError, ValueError, re.error) as exc:
        return [f"cannot load the ledger: {exc!r}"]
    problems = []
    ids = [x.id for x in lessons]
    problems += [f"duplicate id {i}" for i, n in Counter(ids).items() if n > 1]
    for x in lessons:
        if x.stage not in STAGES:
            problems.append(f"{x.id}: unknown stage {x.stage}")
        if not x.guard and not x.detect:
            problems.append(f"{x.id}: needs a guard or a detect rule, or nobody can tell whether it works")
        if x.guard:
            if x.guard.when not in ("", *CONDITIONS):
                problems.append(f"{x.id}: unknown guard condition {x.guard.when}")
            if not x.guard.block or not x.guard.allow:
                problems.append(f"{x.id}: a guard needs block and allow examples")
            for want, examples in ((True, x.guard.block), (False, x.guard.allow)):
                for cmd in examples:
                    found = violations(
                        cmd, [x], "/tmp", lambda _: "main", lambda _, sha: sha[0] == "0",
                        lambda _, branch: branch.startswith("gone/"),
                    )
                    if bool(found) != want:
                        problems.append(f"{x.id}: should {'block' if want else 'allow'}: {cmd}")
    for r in retired:
        if not r.get("id") or not r.get("reason"):
            problems.append("retired entries need id and reason")
    old = subprocess.run(["git", "-C", str(ROOT), "show", f"{base_ref}:tools/workflow/lessons.toml"],
                         capture_output=True, text=True)
    if old.returncode == 0:
        gone = {x["id"] for x in tomllib.loads(old.stdout).get("lesson", [])} - set(ids)
        gone -= {r.get("id") for r in retired}
        problems += [f"{i}: removed without a [[retired]] entry" for i in sorted(gone)]
    return problems


def cmd_check(_: argparse.Namespace) -> int:
    problems = check_ledger()
    for p in problems:
        print(f"FAIL {p}")
    print("WORKFLOW LEDGER OK" if not problems else f"WORKFLOW LEDGER FAIL: {len(problems)}")
    return 1 if problems else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("report", "finish"):
        sub.add_parser(name).add_argument("--days", type=int, default=14)
    note = sub.add_parser("note")
    for flag in ("--lesson", "--what", "--fix"):
        note.add_argument(flag, required=True)
    for name in ("due", "begin", "check"):
        sub.add_parser(name)
    args = parser.parse_args(argv)
    return {"report": cmd_report, "note": cmd_note, "due": cmd_due, "begin": cmd_begin,
            "finish": cmd_finish, "check": cmd_check}[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
