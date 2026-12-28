#!/usr/bin/env python3
"""Run long jobs and wait for them by PID, never by searching process names.

    jobs.py start <name> [--cwd DIR] -- <command> [args...]   start detached; prints PID and log path
    jobs.py adopt <name> --pid PID [--log FILE]               watch a process that already runs
    jobs.py wait <name>... [--timeout SECONDS]                block until all ended (exit 124 on timeout)
    jobs.py status [--all]                                    table: state, age, time since the last log line
    jobs.py stop <name>                                       end a job that `start` created
    jobs.py clean                                             forget jobs that have ended

A job survives this shell and the agent session. `wait` returns the job's exit code and prints when that
run took place. Put `start` and `wait` in one command or in turns, not in parallel calls: when the start is
stopped, `wait` finds the run before it. A process is identified by PID and start time, so a reused PID is
not mistaken for the job. For a job on another host run jobs.py there, or `start` the ssh command itself.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time

JOBS = Path(os.environ.get("IRON_SKIES_JOBS", Path.home() / ".cache" / "iron-skies" / "jobs"))
QUIET_SECONDS = 900
OLD_RUN_SECONDS = 10  # a run that ended longer ago than this before `wait` may not be the one that was meant


def start_ticks(pid: int) -> int | None:
    """Kernel start time of a live process; None when it is gone or a zombie."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return None
    fields = stat.rsplit(")", 1)[1].split()
    return None if fields[0] in "ZX" else int(fields[19])


def job_dir(name: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name):
        raise SystemExit(f"jobs.py: invalid job name '{name}'")
    return JOBS / name


def read_job(name: str) -> dict:
    try:
        return json.loads((job_dir(name) / "job.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise SystemExit(f"jobs.py: no job '{name}' (see jobs.py status --all)") from None


def write_json(path: Path, data: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    tmp.replace(path)


def state_of(name: str) -> tuple[str, int | None]:
    """("running" | "ended" | "lost", exit code). Lost: gone without an exit code (kill -9, reboot)."""
    job = read_job(name)
    if job["ticks"] is not None and start_ticks(job["pid"]) == job["ticks"]:
        return "running", None
    result = job_dir(name) / "exit.json"
    if result.is_file():
        return "ended", json.loads(result.read_text(encoding="utf-8"))["code"]
    return ("ended", 0) if job["adopted"] else ("lost", None)


def run_time(name: str, asked: float) -> str:
    """When the reported run took place. `asked` is the time at which the wait began."""
    job = read_job(name)
    text = time.strftime("started %m-%d %H:%M:%S", time.localtime(job["started"]))
    result = job_dir(name) / "exit.json"
    if not result.is_file():
        return text
    ended = json.loads(result.read_text(encoding="utf-8"))["ended"]
    text += f", ran {ended - job['started']:.0f} s"
    if asked - ended > OLD_RUN_SECONDS:
        text += f", ended {(asked - ended) / 60:.1f} min BEFORE this wait: if you just started it, that start did not run"
    return text


def command_of(args: argparse.Namespace) -> list[str]:
    """The command without the separator; Python versions differ in whether they keep it."""
    return args.command[1:] if args.command[:1] == ["--"] else args.command


def cmd_start(args: argparse.Namespace) -> int:
    command = command_of(args)
    if not command:
        raise SystemExit("jobs.py: no command given")
    d = job_dir(args.name)
    if (d / "job.json").exists() and state_of(args.name)[0] == "running":
        print(f"jobs.py: '{args.name}' is already running", file=sys.stderr)
        return 3
    d.mkdir(parents=True, exist_ok=True)
    (d / "exit.json").unlink(missing_ok=True)
    cwd = os.path.abspath(args.cwd)
    with (d / "log").open("wb") as log:
        proc = subprocess.Popen([sys.executable, os.path.abspath(__file__), "_run", args.name, "--", *command],
                                cwd=cwd, stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
    write_json(d / "job.json", {"pid": proc.pid, "ticks": start_ticks(proc.pid), "adopted": False,
                                "started": time.time(), "cwd": cwd, "command": command, "log": str(d / "log")})
    print(f"started {args.name}: pid {proc.pid}, log {d / 'log'}")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    """The detached parent of the job: runs it and records the exit code."""
    try:
        code = subprocess.call(command_of(args))
    except OSError as exc:
        print(f"jobs.py: {exc}", flush=True)
        code = 127
    write_json(job_dir(args.name) / "exit.json", {"code": code, "ended": time.time()})
    return code


def cmd_adopt(args: argparse.Namespace) -> int:
    ticks = start_ticks(args.pid)
    if ticks is None:
        print(f"jobs.py: no process {args.pid}", file=sys.stderr)
        return 1
    d = job_dir(args.name)
    d.mkdir(parents=True, exist_ok=True)
    (d / "exit.json").unlink(missing_ok=True)
    write_json(d / "job.json", {"pid": args.pid, "ticks": ticks, "adopted": True, "started": time.time(),
                                "cwd": "", "command": [], "log": args.log or ""})
    print(f"watching {args.name}: pid {args.pid} (its exit code cannot be known)")
    return 0


def cmd_wait(args: argparse.Namespace) -> int:
    deadline = time.monotonic() + args.timeout if args.timeout else None
    asked = time.time()
    worst = 0
    for name in args.names:
        while (state := state_of(name))[0] == "running":
            if deadline and time.monotonic() > deadline:
                print(f"{name}: still running after {args.timeout} s")
                return 124
            time.sleep(min(2.0, args.poll))
        code = 1 if state[0] == "lost" else state[1]
        print(f"{name}: {state[0]}" + ("" if state[1] is None else f", exit {state[1]}")
              + f" ({run_time(name, asked)})")
        worst = worst or code
    return worst


def table(all_jobs: bool, recent_hours: float | None = None) -> list[str]:
    """One line per job; without all_jobs only what runs, failed or was lost.

    When recent_hours is set, non-running ended/lost jobs older than that roll up into one summary line.
    """
    lines = []
    older = 0
    now = time.time()
    for d in sorted(JOBS.glob("*/job.json")):
        name = d.parent.name
        job = read_job(name)
        state, code = state_of(name)
        if not all_jobs and state == "ended" and code == 0:
            continue
        if recent_hours is not None and state != "running":
            result = d.parent / "exit.json"
            stamp = (json.loads(result.read_text(encoding="utf-8")).get("ended", job["started"])
                     if result.is_file() else job["started"])
            if now - stamp > recent_hours * 3600:
                older += 1
                continue
        log = Path(job["log"]) if job["log"] else None
        note = ""
        if state == "running":
            note = f"for {(now - job['started']) / 60:.0f} min"
            if log and log.is_file():
                quiet = now - log.stat().st_mtime
                note += f", last output {quiet / 60:.0f} min ago" + (" - STALLED?" if quiet > QUIET_SECONDS else "")
        elif code is not None:
            note = f"exit {code}"
        lines.append(f"job {name}: {state} {note}".rstrip() + (f" (log {log})" if log else ""))
    if older:
        lines.append(f"{older} older failed/lost job(s) (> {recent_hours:g} h; run `python3 tools/workflow/jobs.py clean`)")
    return lines


def cmd_status(args: argparse.Namespace) -> int:
    print("\n".join(table(args.all)) or "no jobs running")
    return 0


def cmd_stop(args: argparse.Namespace) -> int:
    job = read_job(args.name)
    if job["adopted"]:
        print("jobs.py: this job was adopted, not started here; ask its owner to stop it", file=sys.stderr)
        return 1
    if state_of(args.name)[0] != "running":
        print("not running")
        return 0
    for sig, seconds in ((signal.SIGTERM, 10), (signal.SIGKILL, 5)):
        try:
            os.killpg(job["pid"], sig)  # start_new_session made the PID a group leader
        except ProcessLookupError:
            break
        end = time.monotonic() + seconds
        while time.monotonic() < end and state_of(args.name)[0] == "running":
            time.sleep(0.1)
        if state_of(args.name)[0] != "running":
            break
    print(f"stopped {args.name}")
    return 0


def cmd_clean(_: argparse.Namespace) -> int:
    for d in list(JOBS.glob("*/job.json")):
        if state_of(d.parent.name)[0] != "running":
            for f in d.parent.iterdir():
                f.unlink()
            d.parent.rmdir()
    return 0


def _split_start_argv(tail: list[str]) -> tuple[list[str], list[str]]:
    """Split `jobs.py start` args into (header, command) so `--cwd` works after `<name>` too."""
    if "--" in tail:
        idx = tail.index("--")
        return tail[:idx], tail[idx + 1:]
    head: list[str] = []
    have_name = False
    i = 0
    while i < len(tail):
        tok = tail[i]
        if tok in ("-h", "--help"):
            return [tok], []
        if tok == "--cwd":
            if i + 1 < len(tail):
                head.extend(tail[i:i + 2])
                i += 2
            else:
                head.append(tok)
                i += 1
        elif tok.startswith("--cwd="):
            head.append(tok)
            i += 1
        elif not have_name and not tok.startswith("-"):
            head.append(tok)
            have_name = True
            i += 1
        else:
            break
    return head, tail[i:]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("start", usage="%(prog)s <name> [--cwd DIR] -- <command> [args...]")
    p.add_argument("name")
    p.add_argument("--cwd", default=".")
    p = sub.add_parser("_run")
    p.add_argument("name")
    p.add_argument("command", nargs=argparse.REMAINDER)
    p = sub.add_parser("adopt")
    p.add_argument("name")
    p.add_argument("--pid", type=int, required=True)
    p.add_argument("--log")
    p = sub.add_parser("wait")
    p.add_argument("names", nargs="+")
    p.add_argument("--timeout", type=float)
    p.add_argument("--poll", type=float, default=2.0)
    sub.add_parser("status").add_argument("--all", action="store_true")
    sub.add_parser("stop").add_argument("name")
    sub.add_parser("clean")
    raw = sys.argv[1:] if argv is None else list(argv)
    start_cmd: list[str] | None = None
    if raw and raw[0] == "start":
        head, start_cmd = _split_start_argv(raw[1:])
        raw = ["start", *head]
    args = parser.parse_args(raw)
    if start_cmd is not None:
        args.command = start_cmd
    return {"start": cmd_start, "_run": cmd_run, "adopt": cmd_adopt, "wait": cmd_wait,
            "status": cmd_status, "stop": cmd_stop, "clean": cmd_clean}[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
