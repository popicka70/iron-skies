"""Tests of the job runner and the closed-loop referee (tools/workflow)."""

from __future__ import annotations

import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / "tools" / "workflow"
sys.path.insert(0, str(WORKFLOW))

import jobs  # noqa: E402
import loop  # noqa: E402
import status  # noqa: E402

DEFINITION = """
goal = "small"
params = ["name"]
scope = ["src/**", "tools/check_*", "out.bin"]
checks = ["! grep -q bad src/{name}.txt"]
[build]
command = "if [ -f skip ]; then exit 0; fi; cp src/{name}.txt build/out.bin"
artifacts = ["build/out.bin"]
[[metric]]
id = "size"
command = "wc -c < build/out.bin"
pattern = '(\\d+)'
goal = "min"
target = 2
primary = true
[[metric]]
id = "lines"
command = "wc -l < build/out.bin"
pattern = '(\\d+)'
goal = "min"
[limits]
stall = 3
"""


class JobTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.env = {**os.environ, "IRON_SKIES_JOBS": tmp.name}
        patch = mock.patch.object(jobs, "JOBS", Path(tmp.name))
        patch.start()
        self.addCleanup(patch.stop)

    def cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, str(WORKFLOW / "jobs.py"), *args],
                              capture_output=True, text=True, env=self.env, timeout=30)

    def test_wait_returns_the_exit_code_and_the_log_is_kept(self) -> None:
        self.assertEqual(self.cli("start", "a", "--", "bash", "-c", "echo hello; exit 7").returncode, 0)
        p = self.cli("wait", "a", "--poll", "0.05")
        self.assertEqual(p.returncode, 7)
        self.assertRegex(p.stdout, r"^a: ended, exit 7 \(started \d\d-\d\d \d\d:\d\d:\d\d, ran \d+ s\)\n$")
        self.assertEqual((jobs.JOBS / "a" / "log").read_text(), "hello\n")

    def test_wait_says_when_it_reports_a_run_from_before(self) -> None:
        # A guard stopped `start`, and a `wait` sent in parallel reported the run before it as the new one.
        self.cli("start", "gate", "--", "true")
        self.cli("wait", "gate", "--poll", "0.05")
        path = jobs.JOBS / "gate" / "exit.json"
        jobs.write_json(path, {"code": 0, "ended": time.time() - 1200})
        p = self.cli("wait", "gate")
        self.assertEqual((p.returncode, p.stdout.count("\n")), (0, 1))  # one line: `| tail -1` keeps it
        self.assertIn("ended 20.0 min BEFORE this wait", p.stdout)

    def test_a_waiter_does_not_wait_for_itself(self) -> None:
        self.cli("start", "same-name", "--", "true")
        started = time.monotonic()
        subprocess.run(["bash", "-c", f"{sys.executable} {WORKFLOW}/jobs.py wait same-name --poll 0.05"],
                       env=self.env, timeout=10, check=True, stdout=subprocess.DEVNULL)
        self.assertLess(time.monotonic() - started, 5)

    def test_timeout_second_start_and_stop(self) -> None:
        self.cli("start", "b", "--", "sleep", "60")
        self.assertEqual(self.cli("wait", "b", "--timeout", "0.2", "--poll", "0.05").returncode, 124)
        self.assertEqual(self.cli("start", "b", "--", "true").returncode, 3)
        self.assertIn("running", self.cli("status").stdout)
        self.assertEqual(self.cli("stop", "b").returncode, 0)
        self.assertNotEqual(jobs.state_of("b")[0], "running")

    def test_killed_job_is_lost_and_a_reused_pid_is_not_the_job(self) -> None:
        self.cli("start", "c", "--", "sleep", "60")
        job = jobs.read_job("c")
        os.killpg(job["pid"], 9)
        self.assertEqual(self.cli("wait", "c", "--poll", "0.05").returncode, 1)
        self.assertEqual(jobs.state_of("c"), ("lost", None))
        jobs.write_json(jobs.JOBS / "c" / "job.json", {**job, "pid": os.getpid()})
        self.assertEqual(jobs.state_of("c")[0], "lost")

    def test_start_accepts_cwd_before_or_after_name_without_stealing_command_flags(self) -> None:
        with tempfile.TemporaryDirectory() as cwd_dir:
            resolved = os.path.realpath(cwd_dir)
            cases = [
                ("cwd_after", ("start", "cwd_after", "--cwd", cwd_dir, "--", "pwd")),
                ("cwd_eq", ("start", "cwd_eq", f"--cwd={cwd_dir}", "--", "pwd")),
                ("cwd_before", ("start", "--cwd", cwd_dir, "cwd_before", "--", "pwd")),
                ("cwd_no_sep", ("start", "cwd_no_sep", "--cwd", cwd_dir, "pwd")),
            ]
            for name, argv in cases:
                with self.subTest(name=name):
                    self.assertEqual(self.cli(*argv).returncode, 0)
                    self.assertEqual(self.cli("wait", name, "--poll", "0.05").returncode, 0)
                    self.assertEqual((jobs.JOBS / name / "log").read_text().strip(), resolved)
            # A --cwd flag after `--` belongs to the command, not to jobs.py start.
            self.assertEqual(
                self.cli("start", "cmd_cwd", "--", sys.executable, "-c",
                         "import sys; print(' '.join(sys.argv[1:]))", "--cwd", "/other").returncode,
                0,
            )
            self.assertEqual(self.cli("wait", "cmd_cwd", "--poll", "0.05").returncode, 0)
            self.assertEqual((jobs.JOBS / "cmd_cwd" / "log").read_text().strip(), "--cwd /other")

    def test_adopted_process_is_watched_but_not_stopped(self) -> None:
        with subprocess.Popen(["sleep", "60"]) as proc:
            self.cli("adopt", "d", "--pid", str(proc.pid))
            self.assertEqual(jobs.state_of("d")[0], "running")
            self.assertEqual(self.cli("stop", "d").returncode, 1)
            proc.kill()
        self.assertEqual(jobs.state_of("d")[0], "ended")

    def test_table_recent_hours_rolls_up_old_failures_and_keeps_running(self) -> None:
        self.cli("start", "old-fail", "--", "bash", "-c", "exit 1")
        self.cli("wait", "old-fail", "--poll", "0.05")
        jobs.write_json(jobs.JOBS / "old-fail" / "exit.json", {"code": 1, "ended": time.time() - 48 * 3600})
        self.cli("start", "fresh-fail", "--", "bash", "-c", "exit 2")
        self.cli("wait", "fresh-fail", "--poll", "0.05")
        self.cli("start", "still-running", "--", "sleep", "60")
        try:
            rows = jobs.table(False, recent_hours=24)
            self.assertTrue(any("job fresh-fail: ended exit 2" in r for r in rows), rows)
            self.assertTrue(any("job still-running: running" in r for r in rows), rows)
            self.assertFalse(any("job old-fail:" in r for r in rows), rows)
            self.assertTrue(any("1 older failed/lost job(s)" in r for r in rows), rows)
        finally:
            self.cli("stop", "still-running")


class StatusTests(unittest.TestCase):
    def test_next_number_sees_other_branches_and_uncommitted_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            specs = root / "docs" / "specs"
            specs.mkdir(parents=True)

            def git(*args: str) -> None:
                subprocess.run(["git", "-C", tmp, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                                "-c", "commit.gpgsign=false", *args], check=True, capture_output=True)

            git("init", "-q", "-b", "main")
            (specs / "0001-a.md").write_text("a")
            git("add", "docs")
            git("commit", "-q", "-m", "a")
            git("update-ref", "refs/remotes/origin/main", "HEAD")
            git("switch", "-q", "-c", "feature/other")
            (specs / "0004-b.md").write_text("b")
            git("add", "docs")
            git("commit", "-q", "-m", "b")
            git("switch", "-q", "main")
            with mock.patch.object(status, "ROOT", root), \
                    mock.patch.object(status.git, "__kwdefaults__", {"cwd": root}):
                self.assertEqual(status.next_number("specs"), "0005")
                (specs / "0007-c.md").write_text("c")
                self.assertEqual(status.next_number("specs"), "0008")

    def test_worktree_gaps_name_what_a_new_worktree_lacks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            main, lane = Path(tmp) / "main", Path(tmp) / "lane"
            for root in (main, lane):
                (root / "game/assets/terrain/europe-1944").mkdir(parents=True)
            (main / "game/assets/terrain/europe-1944/structures").mkdir()
            (main / "game/assets/terrain/alps-1944").mkdir()
            glb = lane / "game/assets/aircraft/a/a_lod0.glb"
            glb.parent.mkdir(parents=True)
            glb.write_bytes(b"version https://git-lfs.github.com/spec/v1\noid sha256:0\nsize 9\n")
            subprocess.run(["git", "init", "-q", str(lane)], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(lane), "add", "game"], check=True, capture_output=True)
            self.assertEqual(status.worktree_gaps(lane, main), [
                "1 models are Git LFS pointers", "no import cache", "1 terrain sets missing",
                "1 terrain region data link(s) missing"])
            glb.write_bytes(b"glTF")
            (lane / "game/.godot/imported").mkdir(parents=True)
            (lane / "game/assets/terrain/alps-1944").symlink_to(main / "game/assets/terrain/alps-1944")
            (lane / "game/assets/terrain/europe-1944/structures").symlink_to(
                main / "game/assets/terrain/europe-1944/structures")
            self.assertEqual(status.worktree_gaps(lane, main), [])

    def test_import_cache_issues_catches_missing_bptc_stale_md5_and_glslinc(self) -> None:
        import hashlib

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            model_dir = root / "game" / "assets" / "aircraft" / "b24j" / "model"
            shader_dir = root / "game" / "assets" / "shaders"
            imported = root / "game" / ".godot" / "imported"
            for d in (model_dir, shader_dir, imported):
                d.mkdir(parents=True)

            def git(*args: str) -> None:
                subprocess.run(["git", "-C", tmp, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                                "-c", "commit.gpgsign=false", *args], check=True, capture_output=True)

            git("init", "-q", "-b", "main")
            png = model_dir / "b24j_lod0_albedo.png"
            png.write_bytes(b"png-v1")
            h = "0123456789abcdef0123456789abcdef"
            imp = model_dir / "b24j_lod0_albedo.png.import"
            imp.write_text(
                f'[deps]\ndest_files=["res://.godot/imported/b24j_lod0_albedo.png-{h}.bptc.ctex"]\n',
                encoding="utf-8",
            )
            inc = shader_dir / "volumetric_clouds_density.glslinc"
            inc.write_text("// density v1\n", encoding="utf-8")
            git("add", "game/assets")
            git("commit", "-q", "-m", "assets")

            # Old lossless .ctex exists, but .bptc.ctex required by .import is missing (Spec 0114 trap).
            (imported / f"b24j_lod0_albedo.png-{h}.ctex").write_bytes(b"old")
            issues = status.import_cache_issues(root)
            self.assertEqual(len(issues), 1)
            self.assertIn("INCOMPLETE", issues[0])
            self.assertIn("bptc.ctex", issues[0])

            # Creating the .bptc.ctex and matching .md5 makes the cache clean.
            bptc = imported / f"b24j_lod0_albedo.png-{h}.bptc.ctex"
            md5 = imported / f"b24j_lod0_albedo.png-{h}.md5"
            bptc.write_bytes(b"bc7")
            md5.write_text(f'source_md5="{hashlib.md5(b"png-v1").hexdigest()}"\n', encoding="utf-8")
            cloud_res = imported / f"volumetric_clouds_raymarch.glsl-{h}.res"
            cloud_res.write_bytes(b"spirv")
            now = time.time()
            os.utime(png, (now - 10, now - 10))
            os.utime(inc, (now - 10, now - 10))
            os.utime(bptc, (now, now))
            os.utime(cloud_res, (now, now))
            self.assertEqual(status.import_cache_issues(root), [])

            # Updating source bytes with newer mtime triggers STALE (source_md5 mismatch).
            png.write_bytes(b"png-v2")
            os.utime(png, (now + 5, now + 5))
            issues = status.import_cache_issues(root)
            self.assertEqual(len(issues), 1)
            self.assertIn("STALE", issues[0])
            self.assertIn("b24j_lod0_albedo.png", issues[0])

            # Restoring source bytes (matching source_md5 even with newer mtime) produces no false positive.
            png.write_bytes(b"png-v1")
            os.utime(png, (now + 5, now + 5))
            self.assertEqual(status.import_cache_issues(root), [])

            # Touching a clean .glslinc mtime (like git worktree add) must not false-positive.
            os.utime(inc, (now + 10, now + 10))
            self.assertEqual(status.import_cache_issues(root), [])

            # Editing .glslinc locally after volumetric_clouds_*.res flags stale compute shaders.
            inc.write_text("// density v2\n", encoding="utf-8")
            os.utime(inc, (now + 10, now + 10))
            issues = status.import_cache_issues(root)
            self.assertEqual(len(issues), 1)
            self.assertIn("compute shader cache STALE", issues[0])

    def test_owner_checkout_issues_flags_off_main_branch_and_behind(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()

            def git(*args: str) -> None:
                subprocess.run(["git", "-C", tmp, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                                "-c", "commit.gpgsign=false", *args], check=True, capture_output=True)

            git("init", "-q", "-b", "main")
            git("commit", "-q", "--allow-empty", "-m", "base")
            git("update-ref", "refs/remotes/origin/main", "HEAD")
            git("switch", "-q", "-c", "feature/wip")
            git("switch", "-q", "main")
            git("commit", "-q", "--allow-empty", "-m", "ahead")
            git("update-ref", "refs/remotes/origin/main", "HEAD")
            git("switch", "-q", "feature/wip")

            issues = status.owner_checkout_issues(root)
            self.assertTrue(any("on branch 'feature/wip' (not main)" in x for x in issues), issues)
            self.assertTrue(any("1 commits behind origin/main" in x for x in issues), issues)


class LoopTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "repo"
        definitions = Path(tmp.name) / "loops"
        for d in (self.root / "src", self.root / "build", definitions):
            d.mkdir(parents=True)
        (definitions / "t.toml").write_text(DEFINITION)
        for name, value in (("DEFINITIONS", definitions), ("STATE_DIR", Path(tmp.name) / "state")):
            patch = mock.patch.object(loop, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.root)
        self.source = self.root / "src" / "a.txt"
        self.source.write_text("12345678\n")
        (self.root / ".gitignore").write_text("build/\nskip\n")
        for args in (["init", "-q", "-b", "main"], ["config", "user.email", "t@example.invalid"],
                     ["config", "user.name", "t"], ["config", "commit.gpgsign", "false"],
                     ["add", "src", ".gitignore"], ["commit", "-q", "-m", "start"]):
            subprocess.run(["git", *args], check=True)
        self.assertEqual(self.run_loop("start", "t", "--set", "name=a")[0], loop.PROBLEM)  # on main
        subprocess.run(["git", "switch", "-q", "-c", "feature/x"], check=True)
        self.assertEqual(self.run_loop("start", "t", "--set", "name=a")[0], loop.KEEP)

    def run_loop(self, *args: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = loop.main(list(args))
        return code, out.getvalue()

    def step(self, text: str) -> tuple[int, str]:
        self.source.write_text(text)
        return self.run_loop("step", "-m", "try")

    def commits(self) -> int:
        return int(subprocess.check_output(["git", "rev-list", "--count", "HEAD"]))

    def test_better_is_committed_and_the_goal_ends_the_loop(self) -> None:
        self.assertEqual(self.step("1234\n")[0], loop.KEEP)
        code, out = self.step("1\n")
        self.assertEqual((code, self.commits()), (loop.KEEP, 3))
        self.assertIn("DONE", out)
        self.assertIn("| best |", self.run_loop("report")[1])

    def test_worse_or_failing_check_is_undone_and_saved(self) -> None:
        for text, why in (("123456789\n", "worse: size"), ("1\n2\n3\n", "worse: lines"), ("bad\n", "check failed")):
            code, out = self.step(text)
            self.assertIn(why, out)
            self.assertIn(code, (loop.REVERT, loop.STOP))
            self.assertEqual(self.source.read_text(), "12345678\n")
        self.assertEqual((code, self.commits()), (loop.STOP, 1), "three steps without improvement end the loop")
        saved = list((loop.STATE_DIR / "loops").glob("*/1/src/a.txt"))
        self.assertEqual(saved[0].read_text(), "123456789\n")
        # A new start on the branch moves the earlier run, and says where the attempts are now.
        code, out = self.run_loop("start", "t", "--set", "name=a")
        moved = next(p for p in (loop.STATE_DIR / "loops").glob("*/1/src/a.txt")).parents[2]
        self.assertEqual(code, loop.KEEP)
        self.assertIn(str(moved), out)

    def test_new_file_of_a_rejected_step_is_removed_but_saved(self) -> None:
        (self.root / "src" / "new.txt").write_text("x")
        self.step("1234567890\n")
        self.assertFalse((self.root / "src" / "new.txt").exists())
        self.assertTrue(list((loop.STATE_DIR / "loops").glob("*/1/src/new.txt")))

    def test_stale_build_output_is_not_judged(self) -> None:
        (self.root / "skip").touch()  # the build exits 0 without building
        code, out = self.step("1\n")
        self.assertEqual(code, loop.PROBLEM)
        self.assertIn("did not change", out)
        self.assertEqual(self.source.read_text(), "1\n", "a problem must not undo the work")

    def test_gates_and_other_files_are_out_of_reach(self) -> None:
        for rel in ("tools/check_size.py", "README.md"):
            path = self.root / rel
            path.parent.mkdir(exist_ok=True)
            path.write_text("x")
            code, out = self.step("1\n")
            self.assertEqual(code, loop.PROBLEM)
            self.assertIn(rel, out)
            path.unlink()

    def test_shipped_definitions_load(self) -> None:
        with mock.patch.object(loop, "DEFINITIONS", WORKFLOW / "loops"):
            for name, values in (("cockpit-geometry", {"aircraft": "a", "builder": "b"}),
                                 ("frame-time", {"scenario": "s"}), ("allocations", {})):
                loop.load_definition(name, values)
            with self.assertRaises(loop.Problem):
                loop.load_definition("cockpit-geometry", {"aircraft": "a; rm -rf x", "builder": "b"})


if __name__ == "__main__":
    unittest.main()
