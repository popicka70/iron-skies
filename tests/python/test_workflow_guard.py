"""Tests of the workflow guard, the lessons ledger, the hooks and the retro (tools/workflow)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / "tools" / "workflow"
sys.path.insert(0, str(WORKFLOW))

import lessons as ledger  # noqa: E402
import retro  # noqa: E402
import transcripts  # noqa: E402
from shellscan import scan  # noqa: E402


def _row(kind: str, content: object, **extra: object) -> str:
    return json.dumps({"type": kind, "timestamp": "2026-12-25T10:00:00Z",
                       "message": {"role": kind, "content": content}, **extra}) + "\n"


def _bash(command: str) -> str:
    return _row("assistant", [{"type": "tool_use", "id": "t", "name": "Bash", "input": {"command": command}}])


def _error(text: str) -> str:
    return _row("user", [{"type": "tool_result", "tool_use_id": "t", "is_error": True, "content": text}])


class ScanTests(unittest.TestCase):
    def test_quoted_text_heredocs_and_comments_are_not_commands(self) -> None:
        cmds = scan("cat > a.md <<'EOF'\ngit add -A\nEOF\ngit commit -m 'pgrep -f x' # git push origin main\n")
        self.assertEqual([c.argv[0] for c in cmds], ["cat", "git"])

    def test_wrappers_environment_and_directory(self) -> None:
        cmds = scan('cd /a/b && A=1 timeout -k 5 60 flock /tmp/l godot --path game 2>&1 | tail -1', "/x")
        godot = next(c for c in cmds if c.argv[0] == "godot")
        self.assertEqual((godot.cwd, godot.env, godot.piped), ("/a/b", {"A": "1"}, True))

    def test_nested_shells_keep_the_loop_context(self) -> None:
        cmds = scan("ssh host 'while pgrep -f x; do sleep 1; done; echo ok'")
        self.assertEqual([(c.argv[0], c.in_wait_loop) for c in cmds if c.remote],
                         [("pgrep", True), ("sleep", True), ("echo", False)])

    def test_unbalanced_input_does_not_raise(self) -> None:
        for text in ("echo 'a", 'echo "$(ls', "cat <<EOF\nx", "done; done", "`", "a &&", "$(" * 40):
            scan(text)


class LedgerTests(unittest.TestCase):
    def test_shipped_ledger_is_valid(self) -> None:
        self.assertEqual(retro.check_ledger(), [])

    def test_failing_example_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "l.toml"
            path.write_text('[[lesson]]\nid="a"\ntitle="t"\nstage="guard"\nsince=2026-01-01\nfix="f"\n'
                            '[lesson.guard]\nmatch="^rm "\nmessage="m"\nblock=["ls"]\nallow=["rm x"]\n')
            problems = retro.check_ledger(path, base_ref="no-such-ref")
        self.assertEqual(len(problems), 2)

    def test_commit_is_stopped_on_main_only(self) -> None:
        known, _ = ledger.load()
        for branch, count in (("main", 1), ("feature/x", 0), (None, 0)):
            found = ledger.violations("git commit -m x", known, "/r", lambda _cwd, b=branch: b)
            self.assertEqual(len(found), count, branch)

    def test_verdicts(self) -> None:
        lesson = ledger.load()[0][0]
        self.assertEqual(retro.verdict(lesson, 10.0, 0.0, 10), "too early")
        self.assertEqual(retro.verdict(lesson, 10.0, 1.0, 5000), "working")
        self.assertEqual(retro.verdict(lesson, 10.0, 8.0, 5000), "not working")
        self.assertEqual(retro.verdict(lesson, 0.0, 0.0, 5000), "quiet")

    def test_committed_scorecard_holds_only_known_fields(self) -> None:
        if not retro.SCORECARD.is_file():
            self.skipTest("no retro yet")
        allowed = {"date", "days", "sessions", "commands", "errors", "owner_messages", "lessons"}
        for review in json.loads(retro.SCORECARD.read_text())["reviews"]:
            self.assertEqual(set(review), allowed)


class HookTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.env = {**os.environ, "IRON_SKIES_WORKFLOW_STATE": str(self.tmp / "state"),
                    "IRON_SKIES_JOBS": str(self.tmp / "jobs"), "CLAUDE_CONFIG_DIR": str(self.tmp / "claude")}
        self.env.pop("IRON_SKIES_NO_REFLECT", None)

    def hook(self, mode: str, data: object) -> subprocess.CompletedProcess[str]:
        text = data if isinstance(data, str) else json.dumps(data)
        return subprocess.run([sys.executable, str(WORKFLOW / "hook.py"), mode], input=text,
                              capture_output=True, text=True, env=self.env)

    def stop(self, *rows: str, **extra: object) -> dict:
        path = self.tmp / "s.jsonl"
        path.write_text("".join(rows))
        p = self.hook("stop", {"session_id": "s", "transcript_path": str(path), **extra})
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout) if p.stdout else {}

    def test_pretool_denies_and_allows(self) -> None:
        p = self.hook("pretool", {"cwd": "/", "tool_input": {"command": "git add -A"}})
        out = json.loads(p.stdout)["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn("[workflow-guard:broad-git-add]", out["permissionDecisionReason"])
        self.assertEqual(self.hook("pretool", {"tool_input": {"command": "git status"}}).stdout, "")

    def test_a_broken_hook_never_blocks(self) -> None:
        for mode in ("pretool", "stop", "session-start", "unknown"):
            p = self.hook(mode, "not json")
            self.assertEqual((p.returncode, p.stdout), (1, ""), mode)  # 2 would block

    def test_settings_skip_a_missing_hook_script(self) -> None:
        settings = json.loads((ROOT / ".claude" / "settings.json").read_text())
        for groups in settings["hooks"].values():
            command = groups[0]["hooks"][0]["command"]
            p = subprocess.run(["bash", "-c", command], input="{}", capture_output=True, text=True,
                               env={**self.env, "CLAUDE_PROJECT_DIR": str(self.tmp)})
            self.assertEqual((p.returncode, p.stdout), (0, ""))

    def test_reflection_after_friction_in_a_session_that_changed_the_repository(self) -> None:
        friction = [_error("Exit code 1\nboom")] * 3
        commit = _bash("git commit -m x")
        self.assertEqual(self.stop(*friction), {})
        self.assertEqual(self.stop(commit, *friction, stop_hook_active=True), {})
        self.assertEqual(self.stop(commit, *friction, background_tasks=[{"id": "1"}]), {})
        self.assertIn("Automatic reflection", self.stop(commit, *friction)["reason"])
        self.assertEqual(self.stop(commit, *friction), {}, "asked twice for the same friction")

    def test_one_owner_correction_is_enough(self) -> None:
        out = self.stop(_bash("git commit -m x"), _row("user", "Is the game rebuilt so i can run it?"))
        self.assertIn("owner-asks-for-status", out["reason"])


class TranscriptTests(unittest.TestCase):
    def test_owner_text_leaves_out_generated_messages(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.jsonl"
            path.write_text(
                _row("user", "<system-reminder>x</system-reminder>real words")
                + _row("user", "This session is being continued from")
                + _row("user", "meta", isMeta=True)
                + _row("user", '<pasted_content id="1">is it stale?</pasted_content>')
                + "broken line\n")
            self.assertEqual([e.text for e in transcripts.events(path)], ["real words"])


if __name__ == "__main__":
    unittest.main()
