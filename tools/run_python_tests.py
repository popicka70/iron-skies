#!/usr/bin/env python3
"""Parallel Python unittest runner for tests/python/.

Runs each ``test_*.py`` module in a worker process via ``ProcessPoolExecutor``,
prints failure/error details, and emits a standard ``Ran N tests in X.XXXs``
summary compatible with ``tools/run_gates.sh``.
"""

from __future__ import annotations

import argparse
import io
import os
import sys
import time
import unittest
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TESTS_DIR = ROOT / "tests" / "python"


def _run_module(module_path_str: str, tests_dir_str: str) -> tuple[str, int, int, int, int, str]:
    """Run all tests in a single module file in a fresh worker process."""
    module_path = Path(module_path_str)
    tests_dir = Path(tests_dir_str)
    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=str(module_path.parent),
        pattern=module_path.name,
        top_level_dir=str(tests_dir),
    )
    buf = io.StringIO()
    runner = unittest.TextTestRunner(stream=buf, verbosity=1)
    result = runner.run(suite)
    output = buf.getvalue()
    return (
        module_path.name,
        result.testsRun,
        len(result.failures),
        len(result.errors),
        len(result.skipped),
        output,
    )


def discover_test_files(tests_dir: Path) -> list[Path]:
    """Return sorted ``test_*.py`` files under ``tests_dir``."""
    return sorted(p for p in tests_dir.glob("test_*.py") if p.is_file())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--jobs",
        type=int,
        default=min(os.cpu_count() or 4, 8),
        metavar="N",
        help="worker processes (default: min(nproc, 8))",
    )
    parser.add_argument(
        "--serial",
        action="store_true",
        help="run all test modules sequentially in the current process",
    )
    parser.add_argument(
        "--dir",
        type=Path,
        default=DEFAULT_TESTS_DIR,
        help="test directory (default: tests/python)",
    )
    args = parser.parse_args(argv)

    tests_dir = args.dir.resolve()
    files = discover_test_files(tests_dir)
    if not files:
        print(f"No test_*.py files found under {tests_dir}", file=sys.stderr)
        return 2

    start = time.monotonic()
    total_run = 0
    total_failures = 0
    total_errors = 0
    total_skipped = 0
    problem_outputs: list[tuple[str, str]] = []

    if args.serial or args.jobs <= 1:
        for path in files:
            name, ran, failures, errors, skipped, out = _run_module(
                str(path), str(tests_dir)
            )
            total_run += ran
            total_failures += failures
            total_errors += errors
            total_skipped += skipped
            if failures or errors:
                problem_outputs.append((name, out))
    else:
        workers = max(1, min(args.jobs, len(files)))
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futures = {
                pool.submit(_run_module, str(path), str(tests_dir)): path.name
                for path in files
            }
            for fut in as_completed(futures):
                name, ran, failures, errors, skipped, out = fut.result()
                total_run += ran
                total_failures += failures
                total_errors += errors
                total_skipped += skipped
                if failures or errors:
                    problem_outputs.append((name, out))

    elapsed = time.monotonic() - start
    for name, out in sorted(problem_outputs):
        sys.stderr.write(f"=== {name} ===\n{out}\n")

    print(f"Ran {total_run} tests in {elapsed:.3f}s")
    if total_failures or total_errors:
        parts = []
        if total_failures:
            parts.append(f"failures={total_failures}")
        if total_errors:
            parts.append(f"errors={total_errors}")
        if total_skipped:
            parts.append(f"skipped={total_skipped}")
        print(f"FAILED ({', '.join(parts)})")
        return 1

    if total_skipped:
        print(f"OK (skipped={total_skipped})")
    else:
        print("OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
