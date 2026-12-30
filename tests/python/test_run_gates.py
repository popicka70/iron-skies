"""Unit tests for tools/run_gates.sh planning/classification and tools/run_python_tests.py."""

from __future__ import annotations

import fcntl
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUN_GATES = ROOT / "tools" / "run_gates.sh"
RUN_PYTHON_TESTS = ROOT / "tools" / "run_python_tests.py"


def _classify(paths: list[str]) -> list[str]:
    """Run classify_changed_checks from tools/run_gates.sh on synthetic paths."""
    script = (
        f'source <(sed -n "/^ALL_CHECKS=/,/^needs_godot_import()/p" "{RUN_GATES}" | sed "/^needs_godot_import()/d")\n'
        'in_list() { local IFS=","; local item; for item in $1; do [ "$item" = "$2" ] && return 0; done; return 1; }\n'
        "classify_changed_checks\n"
    )
    proc = subprocess.run(
        ["bash", "-c", script],
        input="\n".join(paths) + ("\n" if paths else ""),
        text=True,
        capture_output=True,
        check=True,
    )
    return proc.stdout.strip().split()


class RunGatesTests(unittest.TestCase):
    def test_print_plan_quick_and_skip(self) -> None:
        proc = subprocess.run(
            ["bash", str(RUN_GATES), "--quick", "--skip", "docs", "--print-plan"],
            cwd=str(ROOT),
            text=True,
            capture_output=True,
            check=True,
        )
        self.assertIn("checks: build unittest python licenses sizes timing\n", proc.stdout)

    def test_mutually_exclusive_flags_exit_2(self) -> None:
        proc = subprocess.run(
            ["bash", str(RUN_GATES), "--quick", "--changed", "--print-plan"],
            cwd=str(ROOT),
            text=True,
            capture_output=True,
        )
        self.assertEqual(proc.returncode, 2)

    def test_heavy_gate_waits_for_cross_worktree_lock_while_light_checks_bypass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lock_path = root / "gate.lock"
            fake = root / "repo"
            (fake / "tools" / "workflow").mkdir(parents=True)
            (fake / "tools" / "run_gates.sh").write_text(RUN_GATES.read_text(encoding="utf-8"), encoding="utf-8")
            (fake / "tools" / "run_gates.sh").chmod(0o755)
            (fake / "tools" / "workflow" / "status.py").write_text("import sys; sys.exit(0)\n", encoding="utf-8")
            (fake / "tools" / "check_file_sizes.py").write_text("print('FILE SIZES OK')\n", encoding="utf-8")
            stub_bin = root / "bin"
            stub_bin.mkdir()
            (stub_bin / "dotnet").write_text(
                "#!/bin/sh\necho 'Failed:     0, Passed:     1'\nexit 0\n",
                encoding="utf-8",
            )
            (stub_bin / "dotnet").chmod(0o755)
            identity = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
            subprocess.run(["git", "-C", str(fake), *identity, "init", "-q", "-b", "main"], check=True)
            subprocess.run(["git", "-C", str(fake), "add", "tools"], check=True)
            subprocess.run(["git", "-C", str(fake), *identity, "commit", "-q", "-m", "init"], check=True)

            env = {**os.environ, "IRON_SKIES_GATE_LOCK_FILE": str(lock_path),
                   "PATH": f"{stub_bin}:{os.environ.get('PATH', '')}"}
            env.pop("IRON_SKIES_GATE_LOCKED", None)
            env.pop("IRON_SKIES_NO_GATE_LOCK", None)

            # Hold the cross-worktree lock in-process (O_CLOEXEC) until released explicitly — no wall-clock race.
            lock_fh = lock_path.open("w", encoding="utf-8")
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
            heavy: subprocess.Popen[str] | None = None
            try:
                # Light check (`sizes`) completes while the lock is held.
                light = subprocess.run(
                    ["bash", str(fake / "tools" / "run_gates.sh"), "--only", "sizes"],
                    cwd=str(fake),
                    env=env,
                    text=True,
                    capture_output=True,
                    timeout=30,
                )
                self.assertEqual(light.returncode, 0, light.stdout + light.stderr)
                self.assertNotIn("waiting for", light.stderr)

                # Heavy check (`unittest`) blocks on the lock until released.
                stderr_log = root / "heavy.err"
                with stderr_log.open("w", encoding="utf-8") as err_fh:
                    heavy = subprocess.Popen(
                        ["bash", str(fake / "tools" / "run_gates.sh"), "--only", "unittest"],
                        cwd=str(fake),
                        env=env,
                        stdout=subprocess.PIPE,
                        stderr=err_fh,
                        text=True,
                    )
                    wait_deadline = time.monotonic() + 15.0
                    while time.monotonic() < wait_deadline:
                        if "waiting for" in stderr_log.read_text(encoding="utf-8"):
                            break
                        time.sleep(0.05)
                    self.assertIn("waiting for", stderr_log.read_text(encoding="utf-8"))
                    self.assertIsNone(heavy.poll(), "heavy check must remain blocked while lock is held")

                    lock_fh.close()

                    out, _ = heavy.communicate(timeout=30)
                self.assertEqual(heavy.returncode, 0, out + stderr_log.read_text(encoding="utf-8"))
            finally:
                if not lock_fh.closed:
                    lock_fh.close()
                if heavy is not None and heavy.poll() is None:
                    heavy.kill()
                    heavy.wait(timeout=10)

    def test_unprepared_worktree_refuses_asset_gate_with_exit_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            main = root / "main"
            wt = root / "wt"
            (main / "tools" / "workflow").mkdir(parents=True)
            (main / "game" / "assets" / "terrain" / "normandy-1944" / "structures").mkdir(parents=True)
            (main / "game" / "assets" / "terrain" / "alps-1944").mkdir(parents=True)
            (main / "game" / ".godot" / "imported").mkdir(parents=True)
            (main / "tools" / "run_gates.sh").write_text(RUN_GATES.read_text(encoding="utf-8"), encoding="utf-8")
            (main / "tools" / "run_gates.sh").chmod(0o755)
            for name in ("status.py", "jobs.py"):
                (main / "tools" / "workflow" / name).write_text(
                    (ROOT / "tools" / "workflow" / name).read_text(encoding="utf-8"), encoding="utf-8"
                )
            (main / "game" / "assets" / "terrain" / "normandy-1944" / "region.json").write_text("{}", encoding="utf-8")
            identity = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
            subprocess.run(["git", "-C", str(main), *identity, "init", "-q", "-b", "main"], check=True)
            subprocess.run(["git", "-C", str(main), "add", "tools", "game/assets/terrain/normandy-1944/region.json"],
                           check=True)
            subprocess.run(["git", "-C", str(main), *identity, "commit", "-q", "-m", "init"], check=True)
            subprocess.run(["git", "-C", str(main), "worktree", "add", "-q", "-b", "feature/x", str(wt)], check=True)

            proc = subprocess.run(
                ["bash", str(wt / "tools" / "run_gates.sh"), "--only", "destruction"],
                cwd=str(wt),
                text=True,
                capture_output=True,
            )
            self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
            self.assertIn("tools/new_worktree.sh --here", proc.stderr)
            self.assertIn("terrain sets missing", proc.stderr)

            # --print-plan still works before worktree setup.
            plan = subprocess.run(
                ["bash", str(wt / "tools" / "run_gates.sh"), "--only", "destruction", "--print-plan"],
                cwd=str(wt),
                text=True,
                capture_output=True,
            )
            self.assertEqual(plan.returncode, 0, plan.stderr)

    def test_every_script_has_a_committed_uid(self) -> None:
        body = RUN_GATES.read_text(encoding="utf-8")
        start = body.index("missing_uids() {")
        function = body[start:body.index("\n}\n", start) + 3]
        out = subprocess.run(["bash", "-c", function + "missing_uids"], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual((out.returncode, out.stdout), (0, ""))

    def test_unittest_and_timing_disable_tiered_compilation(self) -> None:
        body = RUN_GATES.read_text(encoding="utf-8")
        functions = ""
        for name in ("in_list() {", "run_timed() {", "last_match() {", "gate_unittest() {", "gate_timing() {"):
            start = body.index("\n" + name)
            functions += body[start:body.index("\n}\n", start) + 3]
        with tempfile.TemporaryDirectory() as tmp:
            stub = Path(tmp) / "dotnet"
            stub.write_text(
                '#!/bin/sh\n'
                'echo "TIERED=${DOTNET_TieredCompilation:-unset}"\n'
                'echo "Failed:     0, Passed:     1"\n',
                encoding="utf-8",
            )
            stub.chmod(0o755)
            for fn in ("gate_unittest", "gate_timing"):
                log = Path(tmp) / f"{fn}.log"
                script = (
                    f'PATH="{tmp}:$PATH"\n'
                    'SELECTED=(unittest timing)\n'
                    'finish() { echo "$@"; }\n'
                    f'{functions}\n'
                    f'{fn} "{log}"\n'
                )
                out = subprocess.run(["bash", "-c", script], cwd=tmp, capture_output=True, text=True, check=True)
                self.assertIn("PASS Failed:     0, Passed:     1", out.stdout, fn)
                self.assertIn("TIERED=0", log.read_text(encoding="utf-8"), fn)

    def test_python_gate_runs_the_fleet_checks_after_a_failed_unit_test(self) -> None:
        body = RUN_GATES.read_text(encoding="utf-8")
        functions = ""
        for name in ("run_timed() {", "last_match() {", "gate_python() {"):
            start = body.index("\n" + name)
            functions += body[start:body.index("\n}\n", start) + 3]
        with tempfile.TemporaryDirectory() as tmp:
            stub = Path(tmp) / "python3"
            for failing, want in (("run_python_tests", "FAIL exit=1 Ran 3 tests FAILED STEPS: unit-tests"),
                                  ("check_crew", "FAIL exit=1 Ran 3 tests FAILED STEPS: crew-stations"),
                                  ("check_station_arcs", "FAIL exit=1 Ran 3 tests FAILED STEPS: station-arcs"),
                                  ("check_damage_data", "FAIL exit=1 Ran 3 tests FAILED STEPS: damage-data"),
                                  ("nothing", "PASS Ran 3 tests")):
                stub.write_text(f'#!/bin/sh\necho "$1"; echo "Ran 3 tests"\ncase "$1" in *{failing}*) exit 1;; esac\n')
                stub.chmod(0o755)
                log = Path(tmp) / f"{failing}.log"
                script = f'PATH="{tmp}:$PATH"; finish() {{ echo "$@"; }}\n{functions}\ngate_python "{log}"'
                out = subprocess.run(["bash", "-c", script], cwd=tmp, capture_output=True, text=True)
                self.assertEqual(out.stdout.strip(), want, out.stderr)
                self.assertEqual(log.read_text().count("tools/"), 6, "all six steps run")

    def test_linked_terrain_sets_are_ignored_and_sample_regions_are_not(self) -> None:
        # git reads a path that does not exist as a file, which is also how it sees the links of a worktree.
        terrain = "game/assets/terrain/"
        ignored = [terrain + x for x in ("lane-test-1944", "water-lane-test-1944", "normandy-1944/structures",
                                         "europe-1944/forests", "europe-1944/traffic")]
        visible = [terrain + x for x in ("europe-1944/new.json", "normandy-1944/new.json", "rock/new.png")]
        out = subprocess.run(["git", "check-ignore", *ignored, *visible], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(out.stdout.split(), ignored)

    def test_classify_docs_only(self) -> None:
        self.assertEqual(_classify([]), ["docs"])
        self.assertEqual(_classify(["README.md", "docs/wiki/INDEX.md"]), ["docs"])
        self.assertEqual(
            _classify(["docs/assets-and-licensing.md"]),
            ["licenses", "docs"],
        )

    def test_classify_python_tools_only(self) -> None:
        self.assertEqual(
            _classify(["tools/mapgen/era/france.toml", "tests/python/test_landmarks.py"]),
            ["python", "licenses", "docs", "sizes"],
        )

    def test_classify_game_non_fm(self) -> None:
        self.assertEqual(
            _classify(["game/scripts/CameraCinemaModel.cs", "game/assets/shaders/sky.gdshader"]),
            ["build", "unittest", "licenses", "docs", "sizes", "timing"],
        )
        self.assertEqual(
            _classify(["game/scripts/CameraCinemaModel.cs", "tools/capture_showcase_clip.sh"]),
            ["build", "unittest", "python", "licenses", "docs", "sizes", "timing"],
        )
        self.assertEqual(
            _classify(["game/assets/aircraft/spitfire-mk9/damage.json"]),
            ["build", "unittest", "python", "licenses", "docs", "sizes", "timing"],
        )

    def test_classify_full_gate_triggers(self) -> None:
        full = [
            "build", "unittest", "python", "licenses", "docs", "sizes",
            "takeoffs", "mission", "formation", "strike", "gunner", "destruction", "net", "alloc",
            "timing",
        ]
        for trigger in (
            "src/IronSkies.FlightModel/AircraftSimulator.cs",
            "game/assets/aircraft/spitfire-mk9/aircraft.json",
            "game/assets/aircraft/spitfire-mk9/aero.csv",
            "game/scripts/Main.cs",
            "game/scripts/Main.Camera.cs",
            "game/scripts/MultiplayerMain.cs",
            "game/scripts/MultiplayerMain.Network.cs",
            "game/scripts/World/StructureStreamer.cs",
            "game/scripts/World/StructureStreamer.Landmarks.cs",
            "game/project.godot",
            "tools/run_gates.sh",
        ):
            with self.subTest(trigger=trigger):
                self.assertEqual(_classify([trigger]), full)

    def test_alloc_and_timing_run_alone_after_parallel_pool(self) -> None:
        body = RUN_GATES.read_text(encoding="utf-8")
        priority_line = next(line for line in body.splitlines() if line.startswith("PRIORITY_ORDER="))
        all_line = next(line for line in body.splitlines() if line.startswith("ALL_CHECKS="))
        self.assertIn("alloc", all_line)
        self.assertIn("timing", all_line)
        self.assertNotIn("alloc", priority_line)
        self.assertNotIn("timing", priority_line)
        self.assertLess(body.index("run_check alloc &"), body.index("run_check timing &"))


class RunPythonTestsRunnerTests(unittest.TestCase):
    def test_parallel_and_serial_runner_on_temp_suite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            (tdir / "test_alpha.py").write_text(
                "import unittest\n"
                "class A(unittest.TestCase):\n"
                "    def test_ok(self): self.assertEqual(1 + 1, 2)\n",
                encoding="utf-8",
            )
            (tdir / "test_beta.py").write_text(
                "import unittest\n"
                "class B(unittest.TestCase):\n"
                "    def test_ok_1(self): self.assertTrue(True)\n"
                "    def test_ok_2(self): self.assertEqual('a', 'a')\n",
                encoding="utf-8",
            )
            for flag in ("--serial", "--jobs=2"):
                proc = subprocess.run(
                    [sys.executable, str(RUN_PYTHON_TESTS), "--dir", str(tdir), flag],
                    text=True,
                    capture_output=True,
                    check=True,
                )
                self.assertIn("Ran 3 tests in ", proc.stdout)
                self.assertIn("OK", proc.stdout)

            (tdir / "test_fail.py").write_text(
                "import unittest\n"
                "class F(unittest.TestCase):\n"
                "    def test_bad(self): self.assertEqual(1, 2)\n",
                encoding="utf-8",
            )
            proc_fail = subprocess.run(
                [sys.executable, str(RUN_PYTHON_TESTS), "--dir", str(tdir), "--jobs=2"],
                text=True,
                capture_output=True,
            )
            self.assertEqual(proc_fail.returncode, 1)
            self.assertIn("Ran 4 tests in ", proc_fail.stdout)
            self.assertIn("FAILED (failures=1)", proc_fail.stdout)


if __name__ == "__main__":
    unittest.main()
