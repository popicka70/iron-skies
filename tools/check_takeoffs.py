#!/usr/bin/env python3
"""Golden take-off check for every flyable aircraft.

Runs the headless take-off smoke test for every aircraft id under
``game/assets/aircraft/`` that has an ``aircraft.json`` (folders without one
are skipped and listed), plus the canonical default run without ``--aircraft``
(the command documented in AGENTS.md), and compares each result with
``tests/data/takeoff_goldens.json``.

Each run is::

    godot --headless --path game scenes/Main.tscn -- --takeoff-test \
        --aircraft <id> --start-location airfield

Headless runs need no GPU lock (only windowed/GPU runs take
``/tmp/iron-skies-gpu.lock``), so ``--jobs`` may run several at once. The
simulation step is deterministic, so distance/tick/hash are stable; the Ju 88
take-off has been observed to be flaky — verify a suspected flake by running
that type twice before trusting a CHANGED verdict.

Parsed lines (see ``Main.cs`` ``_takeoffTest`` block)::

    [takeoff] success at <m> m (<s>s, <v> m/s)
    [takeoff] finish tick=<t> hash=<h>
    [takeoff] fail: <reason>

Every run uses an isolated user-data dir (``XDG_DATA_HOME`` pointed at
``build/gates/xdg/``), so no saved ``settings.cfg`` is read or written and the
results never depend on — and never touch — the developer's settings. The
golden file pins distance (m), tick and hash for each success, or the failure
reason for a pinned non-success. The ``default`` entry pins the run without
``--aircraft``; with no saved settings that resolves to the built-in default
aircraft (spitfire-mk9) and the built-in theatre resolution.

Usage::

    python3 tools/check_takeoffs.py                 # compare against goldens
    python3 tools/check_takeoffs.py --update        # rewrite the golden file
    python3 tools/check_takeoffs.py --only ju88-a4,p38j --jobs 2
    python3 tools/check_takeoffs.py --globe          # pinned Normandy runway, ECEF hashes
    python3 tools/check_takeoffs.py --timeout 300 --jobs 4

Exit status is non-zero on any difference (CHANGED/FAILED/MISSING) so CI and
the orchestrator gate on it.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AIRCRAFT_DIR = ROOT / "game" / "assets" / "aircraft"
GOLDEN_PATH = ROOT / "tests" / "data" / "takeoff_goldens.json"
GLOBE_GOLDEN_PATH = ROOT / "tests" / "data" / "globe_takeoff_goldens.json"
GLOBE_AIRCRAFT = ("spitfire-mk9", "c47", "p38j")
GAME_PATH = ROOT / "game"
# Isolated Godot user-data root (same style as tools/mapgen/review_*.py):
# Godot resolves user:// under $XDG_DATA_HOME/godot/app_userdata/<project>,
# so settings.cfg (and every other saved value) stays out of the picture.
USER_DATA_HOME = ROOT / "build" / "gates" / "xdg"

SUCCESS_RE = re.compile(
    r"\[takeoff\] success at (\d+(?:\.\d+)?) m \((\d+)s, (\d+(?:\.\d+)?) m/s\)")
FINISH_RE = re.compile(r"\[takeoff\] finish tick=(\d+) hash=([0-9A-Fa-f]+)")
FAIL_RE = re.compile(r"\[takeoff\] fail: ([^;\n]+)")
GLOBE_RE = re.compile(
    r"\[globe-golden\] aircraft=(?P<aircraft>\S+) runway=(?P<runway>\S+) "
    r"terrain=(?P<terrain_sha256>[a-f0-9]{64}) datum=(?P<datum_sha256>[a-f0-9]{64}) "
    r"distance=(?P<distance_m>\d+\.\d+)m tick=(?P<tick>\d+) hash=(?P<hash>[A-F0-9]{16})")


@dataclass
class TakeoffResult:
    """One parsed take-off run. ``fail`` set means the game reported failure."""

    distance_m: float | None = None
    seconds: int | None = None
    speed_ms: float | None = None
    tick: int | None = None
    hash: str | None = None
    fail: str | None = None
    runway: str | None = None
    terrain_sha256: str | None = None
    datum_sha256: str | None = None

    @property
    def ran(self) -> bool:
        """True when the game printed a take-off outcome (success or fail)."""
        return self.fail is not None or (
            self.distance_m is not None and self.tick is not None
            and self.hash is not None)


def parse_takeoff_log(text: str) -> TakeoffResult | None:
    """Parse ``[takeoff]`` outcome lines from a Godot log.

    Returns ``None`` when the log carries no outcome at all (crash, timeout,
    wrong invocation); the per-second ``[takeoff] t=...`` progress lines and
    the ``lift-off``/``control`` lines are ignored.
    """
    result = TakeoffResult()
    success = SUCCESS_RE.search(text)
    finish = FINISH_RE.search(text)
    fail = FAIL_RE.search(text)
    if success:
        result.distance_m = float(success.group(1))
        result.seconds = int(success.group(2))
        result.speed_ms = float(success.group(3))
    if finish:
        result.tick = int(finish.group(1))
        result.hash = finish.group(2).upper()
    if fail:
        result.fail = fail.group(1).strip()
    if not result.ran and not success and not finish and not fail:
        return None
    return result


def discover_aircraft(assets_dir: Path) -> tuple[list[str], list[tuple[str, str]]]:
    """Return (flyable ids, skipped folders with reasons).

    A folder is flyable when it contains ``aircraft.json``. Every other entry
    under ``assets_dir`` is reported as skipped with the reason.
    """
    ids: list[str] = []
    skipped: list[tuple[str, str]] = []
    if not assets_dir.is_dir():
        return ids, skipped
    for entry in sorted(assets_dir.iterdir()):
        if not entry.is_dir():
            continue  # stray files (LICENSE, …) are not aircraft candidates
        if (entry / "aircraft.json").is_file():
            ids.append(entry.name)
        else:
            skipped.append((entry.name, "no aircraft.json (not a flyable aircraft)"))
    return ids, skipped


def build_command(godot: str, aircraft_id: str | None, globe: bool = False) -> list[str]:
    """The exact take-off smoke-test command for one aircraft (or the default)."""
    cmd = [godot, "--headless", "--path", str(GAME_PATH), "scenes/Main.tscn", "--"]
    if globe:
        if aircraft_id is None:
            raise ValueError("globe takeoffs require a pinned aircraft")
        cmd += ["--globe-takeoff-golden"]
    else:
        cmd += ["--takeoff-test", "--start-location", "airfield"]
    if aircraft_id is not None:
        cmd += ["--aircraft", aircraft_id]
    return cmd


def build_env(data_home: Path) -> dict:
    """Environment for one headless run: isolated user data, rest inherited.

    ``XDG_DATA_HOME`` is the repo's established isolation style (see
    ``tools/mapgen/review_water.py``); Godot then keeps ``settings.cfg``,
    logs and caches under ``data_home/godot/app_userdata/<project>`` instead
    of the developer's ``~/.local/share``.
    """
    env = dict(os.environ)
    env["XDG_DATA_HOME"] = str(data_home)
    return env


def run_one(
    godot: str, aircraft_id: str | None, timeout: float, globe: bool = False,
) -> tuple[TakeoffResult | None, str]:
    """Run one take-off test; return (parsed result or None, note)."""
    cmd = build_command(godot, aircraft_id, globe)
    profile = os.environ.get("XDG_DATA_HOME") if globe else None
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout,
            cwd=str(ROOT), env=build_env(Path(profile) if profile else USER_DATA_HOME))
    except subprocess.TimeoutExpired:
        return None, f"timeout after {timeout:g}s"
    except OSError as exc:
        return None, f"cannot start godot: {exc}"
    text = proc.stdout + proc.stderr
    if globe:
        match = GLOBE_RE.search(text)
        if proc.returncode != 0 or not match or match["aircraft"] != aircraft_id:
            return None, f"globe outcome missing or invalid (exit={proc.returncode}): {text.strip()[-1200:]}"
        return TakeoffResult(
            distance_m=float(match["distance_m"]), tick=int(match["tick"]), hash=match["hash"],
            runway=match["runway"], terrain_sha256=match["terrain_sha256"],
            datum_sha256=match["datum_sha256"]), ""
    result = parse_takeoff_log(text)
    note = "" if proc.returncode == 0 else f"exit={proc.returncode}"
    return result, note


def golden_entry(result: TakeoffResult) -> dict:
    """The JSON object stored in the golden file for one observed result."""
    if result.fail is not None:
        return {"fail": result.fail}
    entry = {
        "distance_m": result.distance_m,
        "tick": result.tick,
        "hash": result.hash,
    }
    if result.runway is not None:
        entry.update(runway=result.runway, terrain_sha256=result.terrain_sha256,
                     datum_sha256=result.datum_sha256)
    return entry


def compare(result: TakeoffResult | None, golden: dict | None) -> str:
    """OK / CHANGED / FAILED / MISSING for one run against its golden entry."""
    if golden is None:
        return "MISSING"
    if result is None or not result.ran:
        return "FAILED"
    if result.fail is not None:
        expected = golden.get("fail")
        return "OK" if result.fail == expected else "CHANGED"
    if "fail" in golden:
        return "CHANGED"
    if any(golden.get(key) != value for key, value in golden_entry(result).items()):
        return "CHANGED"
    return "OK"


def load_golden(path: Path) -> dict:
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def format_row(aircraft_id: str, result: TakeoffResult | None, status: str,
               note: str) -> str:
    if result is not None and result.fail is not None:
        distance = tick = hash_ = "-"
        detail = f"fail: {result.fail}"
    elif result is not None and result.ran:
        distance = f"{result.distance_m:.3f}" if result.runway else f"{result.distance_m:g}"
        tick = str(result.tick)
        hash_ = result.hash
        detail = result.runway or f"{result.seconds}s, {result.speed_ms:g} m/s"
    else:
        distance = tick = hash_ = "-"
        detail = note or "no [takeoff] outcome in log"
    suffix = f"  ({note})" if note else ""
    return (f"{aircraft_id:<16} {distance:>8} {tick:>7} {hash_:<16} "
            f"{status:<7} {detail}{suffix}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", metavar="ID1,ID2",
                        help="check only these aircraft ids (comma-separated)")
    parser.add_argument("--jobs", type=int, default=2, metavar="N",
                        help="parallel headless runs (default 2)")
    parser.add_argument("--timeout", type=float, default=300.0, metavar="SEC",
                        help="per-run wall timeout in seconds (default 300)")
    parser.add_argument("--update", action="store_true",
                        help="rewrite the golden file from the observed results")
    parser.add_argument("--globe", action="store_true",
                        help="check the three pinned Normandy globe takeoffs")
    parser.add_argument("--goldens", type=Path,
                        help="override the flat or globe golden file")
    args = parser.parse_args(argv)
    args.goldens = args.goldens or (GLOBE_GOLDEN_PATH if args.globe else GOLDEN_PATH)
    if args.globe and args.goldens.resolve() == GOLDEN_PATH.resolve():
        parser.error("--globe cannot use the flat golden file")

    godot = shutil.which("godot")
    if godot is None:
        print("error: godot not found on PATH", file=sys.stderr)
        return 2

    ids, skipped = discover_aircraft(AIRCRAFT_DIR)
    if args.globe:
        if missing := set(GLOBE_AIRCRAFT) - set(ids):
            parser.error(f"missing globe aircraft: {', '.join(sorted(missing))}")
        ids, skipped = list(GLOBE_AIRCRAFT), []
    if args.only:
        wanted = [item.strip() for item in args.only.split(",") if item.strip()]
        unknown = [item for item in wanted if item not in ids]
        if unknown:
            print(f"error: unknown aircraft id(s): {', '.join(unknown)}",
                  file=sys.stderr)
            return 2
        ids = wanted
    if not ids:
        print("error: no flyable aircraft found", file=sys.stderr)
        return 2

    for name, reason in skipped:
        print(f"skip {name}: {reason}")

    USER_DATA_HOME.mkdir(parents=True, exist_ok=True)
    golden = load_golden(args.goldens)
    aircraft_goldens = golden.get("aircraft", {})

    # The default run (no --aircraft) is part of the full sweep; --only narrows
    # to the listed aircraft ids.
    runs: list[tuple[str, str | None]] = [(aircraft_id, aircraft_id) for aircraft_id in ids]
    if not args.only and not args.globe:
        runs.append(("default", None))

    results: dict[str, tuple[TakeoffResult | None, str]] = {}
    total = len(runs)
    done = 0

    def worker(item: tuple[str, str | None]) -> tuple[str, tuple[TakeoffResult | None, str]]:
        label, aircraft_id = item
        if args.globe:
            return label, run_one(godot, aircraft_id, args.timeout, globe=True)
        return label, run_one(godot, aircraft_id, args.timeout)

    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        for label, outcome in pool.map(worker, runs):
            results[label] = outcome
            done += 1
            result, note = outcome
            status = ("ran" if result is not None and result.ran
                      else "no outcome")
            print(f"[{done}/{total}] {label}: {status}"
                  + (f" ({note})" if note else ""), flush=True)

    print()
    header = (f"{'aircraft':<16} {'distance':>8} {'tick':>7} {'hash':<16} "
              f"{'status':<7} detail")
    print(header)
    print("-" * len(header))
    bad = 0
    for label, _ in runs:
        result, note = results[label]
        if label == "default":
            entry = golden.get("default")
        else:
            entry = aircraft_goldens.get(label)
        status = compare(result, entry)
        if status != "OK":
            bad += 1
        print(format_row(label, result, status, note))

    if args.update:
        # Merge into the existing golden so --only does not drop the other
        # aircraft's entries.
        updated = {
            "_comment": ("Golden take-off results, one entry per flyable aircraft "
                         "id plus the default run without --aircraft. Every run uses "
                         "an isolated user-data dir (XDG_DATA_HOME=build/gates/xdg), "
                         "so results never depend on the developer's settings.cfg. "
                         "Regenerate with: python3 tools/check_takeoffs.py --update"),
            "command": ("godot --headless --path game scenes/Main.tscn -- "
                        "--takeoff-test --aircraft <id> --start-location airfield"),
            "aircraft": dict(aircraft_goldens),
        }
        if args.globe:
            updated["_comment"] = ("ECEF state and ellipsoid ground-track distance at takeoff finish "
                                   "on the pinned Normandy runway. Rerun runway fixtures before updating.")
            updated["command"] = ("godot --headless --path game scenes/Main.tscn -- "
                                  "--globe-takeoff-golden --aircraft <id>")
        if "default" in golden:
            updated["default"] = golden["default"]
        missing_runs = []
        for label, aircraft_id in runs:
            result, note = results[label]
            if result is None or not result.ran:
                missing_runs.append(f"{label} ({note or 'no outcome'})")
                continue
            if label == "default":
                updated["default"] = golden_entry(result)
            else:
                updated["aircraft"][aircraft_id] = golden_entry(result)
        if missing_runs:
            print(f"\n--update: not recorded (no outcome): {', '.join(missing_runs)}",
                  file=sys.stderr)
        else:
            with args.goldens.open("w", encoding="utf-8") as handle:
                json.dump(updated, handle, indent=2, sort_keys=False)
                handle.write("\n")
            print(f"\n--update: wrote {args.goldens} "
                  f"({len(updated['aircraft'])} aircraft{' + default' if 'default' in updated else ''})")
        return 1 if missing_runs else 0

    print(f"\n{bad} difference(s)" if bad else "\nall aircraft OK")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())