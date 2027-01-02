"""Tests of the workflow guard, the lessons ledger, the hooks and the retro (tools/workflow)."""

from __future__ import annotations

import contextlib
from datetime import date, datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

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


def _agy_planner(*calls: tuple[str, dict[str, object]]) -> str:
    encoded = [{"name": name, "args": {k: json.dumps(v) if isinstance(v, str) else v for k, v in args.items()}}
               for name, args in calls]
    return json.dumps({"type": "PLANNER_RESPONSE", "created_at": "2026-12-25T10:00:00Z",
                       "tool_calls": encoded}) + "\n"


def _agy_user(text: str, source: str = "USER_EXPLICIT") -> str:
    return json.dumps({"type": "USER_INPUT", "source": source, "created_at": "2026-12-25T10:00:00Z",
                       "content": f"<USER_REQUEST>\n{text}\n</USER_REQUEST>\n<ADDITIONAL_METADATA>\nnow\n</ADDITIONAL_METADATA>"}) + "\n"


def _agy_generic(content: str = "", status: str = "DONE", **extra: object) -> str:
    return json.dumps({"type": "GENERIC", "status": status, "created_at": "2026-12-25T10:00:00Z",
                       "content": content, **extra}) + "\n"


class ScanTests(unittest.TestCase):
    def test_quoted_text_heredocs_and_comments_are_not_commands(self) -> None:
        cmds = scan("cat > a.md <<'EOF'\ngit add -A\nEOF\ngit commit -m 'pgrep -f x' # git push origin main\n")
        self.assertEqual([c.argv[0] for c in cmds], ["cat", "git"])

    def test_wrappers_environment_and_directory(self) -> None:
        cmds = scan('cd /a/b && A=1 timeout -k 5 60 flock /tmp/l godot --path game 2>&1 | tail -1', "/x")
        godot = next(c for c in cmds if c.argv[0] == "godot")
        self.assertEqual((godot.cwd, godot.env, godot.piped), ("/a/b", {"A": "1"}, True))
        # VAR=val placed directly after timeout/flock is not a shell env assignment (execvp fails),
        # whereas `env VAR=val` after timeout/flock is valid.
        bad = scan('flock /tmp/l timeout 60 XDG_DATA_HOME=/tmp/xdg godot --path game')
        self.assertEqual(bad[0].argv[0], "godot")
        self.assertNotIn("XDG_DATA_HOME", bad[0].env)
        good = scan('flock /tmp/l timeout 60 env XDG_DATA_HOME=/tmp/xdg godot --path game')
        self.assertEqual(good[0].env.get("XDG_DATA_HOME"), "/tmp/xdg")

    def test_nested_shells_keep_the_loop_context(self) -> None:
        cmds = scan("ssh host 'while pgrep -f x; do sleep 1; done; echo ok'")
        self.assertEqual([(c.argv[0], c.in_wait_loop) for c in cmds if c.remote],
                         [("pgrep", True), ("sleep", True), ("echo", False)])

    def test_a_substitution_has_the_loop_context_of_its_own_command(self) -> None:
        for line, waits in (
            ('while [ -n "$(ps)" ]; do sleep 5; done', True),
            ("until test 0 = `ps`; do sleep 5; done", True),
            ("while true; do N=$(ps); sleep 5; done", True),
            ("while true; do for p in $(ps); do echo; done; sleep 5; done", True),
            ("while true; do echo $(echo $(ps)); done", True),
            ("for p in $(ps); do echo $p; done", False),
            ("while sleep 5; do break; done; N=$(ps)", False),
            ('while read -r x; do echo; done <<< "$(ps)"', False),
            ("cat <<'EOF'\nmethods while idle\nEOF\nN=$(ps)", False),
            ('echo "wait while idle" $(ps)', False),
        ):
            self.assertEqual([c.in_wait_loop for c in scan(line) if c.argv[0] == "ps"], [waits], line)

    def test_command_v_looks_up_and_does_not_run(self) -> None:
        self.assertEqual([c.argv[0] for c in scan("command -v godot; command -pv godot; command -V godot")], ["command"] * 3)
        self.assertEqual([c.argv[0] for c in scan("command godot; command -p godot")], ["godot"] * 2)

    def test_a_heredoc_in_a_substitution_does_not_hide_the_next_command(self) -> None:
        for start, end in (("<<'EOF'", "EOF"), ("<<EOF", "EOF"), ('<<-"EOF"', "\tEOF")):
            for body in ("Blender's Python", 'a 5" gun', "1) one", ":-(", "it's (\n\nEOF2"):
                line = f'gh pr create --body "$(cat {start}\n{body}\n{end}\n)" && git push origin main'
                self.assertIn("git push origin main", [c.text for c in scan(line)], line)
        for line in ('echo "$((1<<n))"\ngit push', "x=$(cat <<< 'a')\ngit push", "x=$(cat <<EOF\nno end)\ngit push"):
            self.assertIn("git push", [c.text for c in scan(line)], line)

    def test_unbalanced_input_does_not_raise(self) -> None:
        for text in ("echo 'a", 'echo "$(ls', "cat <<EOF\nx", "done; done", "`", "a &&", "$(" * 40):
            scan(text)

    def test_stdout_redirect_tracks_stdout_only(self) -> None:
        self.assertEqual(scan("git show HEAD:a.glb > /tmp/old.glb")[0].stdout_redirect, "/tmp/old.glb")
        self.assertEqual(scan("git show HEAD:a.glb >/dev/null 2>&1")[0].stdout_redirect, "/dev/null")
        self.assertEqual(scan("git show HEAD:a.glb 2>/tmp/err.txt")[0].stdout_redirect, "")
        self.assertEqual(scan("git show HEAD:a.glb | git lfs smudge > /tmp/old.glb")[0].stdout_redirect, "")
        self.assertEqual(scan("git show HEAD:a.glb | git lfs smudge > /tmp/old.glb")[1].stdout_redirect, "/tmp/old.glb")

    def test_isolate_godot_profile_sets_absolute_xdg_after_source(self) -> None:
        known = [x for x in ledger.load()[0] if x.id == "godot-owner-profile"]
        self.assertEqual(
            ledger.violations("source tools/lib/godot_profile.sh && isolate_godot_profile repro && godot --path game", known),
            [],
        )
        self.assertEqual(
            ledger.violations("bash -c 'set -euo pipefail; . tools/lib/godot_profile.sh; isolate_godot_profile repro; godot --headless --path game'", known),
            [],
        )
        self.assertTrue(ledger.violations("source tools/lib/godot_profile.sh && godot --path game", known))
        self.assertTrue(ledger.violations("isolate_godot_profile repro && godot --path game", known))
        self.assertTrue(ledger.violations("source tools/lib/godot_profile.sh && isolate_godot_profile && godot --path game", known))
        self.assertTrue(ledger.violations("export XDG_DATA_HOME=rel/xdg; source tools/lib/godot_profile.sh && isolate_godot_profile repro && godot --path game", known))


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

    def test_merge_is_stopped_when_main_moved_on_the_server(self) -> None:
        def git(where: Path, *args: str) -> str:
            identity = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
            return subprocess.run(["git", "-C", str(where), *identity, *args], check=True, text=True,
                                  capture_output=True).stdout.strip()

        def commit(where: Path, name: str) -> str:
            git(where, "commit", "-q", "--allow-empty", "-m", name)
            return git(where, "rev-parse", "HEAD")

        def merge_is_stopped(sha: str, cwd: str) -> bool:
            return bool(ledger.violations(f"gh pr merge 1 --merge --match-head-commit {sha}", known, cwd, None,
                                          lambda where, head: ledger.lacks_main(where, head, mine)))

        known = [x for x in ledger.load()[0] if x.id == "merge-behind-main"]
        with tempfile.TemporaryDirectory() as tmp:
            server, mine, other = (Path(tmp) / name for name in ("server.git", "mine", "other"))
            git(Path(tmp), "init", "-q", "--bare", "-b", "main", str(server))
            for clone in (mine, other):
                git(Path(tmp), "clone", "-q", str(server), str(clone))
            git(mine, "switch", "-q", "-C", "main")
            commit(mine, "start")
            git(mine, "push", "-q", "origin", "main")
            git(mine, "switch", "-q", "-c", "feature/x")
            tested = commit(mine, "work")
            self.assertFalse(merge_is_stopped(tested, str(mine)))

            git(other, "pull", "-q", "origin", "main")
            commit(other, "somebody else")
            git(other, "push", "-q", "origin", "HEAD:main")
            self.assertEqual(git(mine, "rev-list", "--count", "HEAD..origin/main"), "0")  # not fetched: looks fine
            self.assertTrue(merge_is_stopped(tested, str(mine)))
            self.assertFalse(merge_is_stopped(tested, tmp), "another directory is not our business")

            git(mine, "fetch", "-q")
            self.assertTrue(merge_is_stopped(tested, str(mine)))
            git(mine, "merge", "-q", "--no-edit", "origin/main")
            self.assertFalse(merge_is_stopped(git(mine, "rev-parse", "HEAD"), str(mine)))

            git(mine, "remote", "set-url", "origin", str(Path(tmp) / "gone"))
            self.assertFalse(merge_is_stopped(tested, str(mine)), "no answer: the command passes")

            # Another repository's working directory (even without --match-head-commit) is not blocked,
            # whereas explicitly targeting -R popicka70/iron-skies from another directory still is.
            branch_fn = lambda where: ledger.current_branch(where, mine)  # noqa: E731
            stale_fn = lambda where, head: ledger.lacks_main(where, head, mine)  # noqa: E731
            self.assertEqual(ledger.violations("gh pr merge 5 --merge", known, tmp, branch_fn, stale_fn), [])
            self.assertTrue(ledger.violations("gh pr merge 5 -R popicka70/iron-skies --merge", known, tmp, branch_fn, stale_fn))
            self.assertEqual(
                ledger.violations(f"gh pr merge 5 -R other/iron-skies-tools --merge --match-head-commit {tested}", known, str(mine), branch_fn, stale_fn),
                [],
            )

    def test_delete_remote_branch_is_stopped_when_branch_already_gone(self) -> None:
        def git(where: Path, *args: str) -> str:
            identity = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
            return subprocess.run(["git", "-C", str(where), *identity, *args], check=True, text=True,
                                  capture_output=True).stdout.strip()

        known = [x for x in ledger.load()[0] if x.id == "delete-merged-remote-branch"]
        with tempfile.TemporaryDirectory() as tmp:
            server, mine = Path(tmp) / "server.git", Path(tmp) / "mine"
            git(Path(tmp), "init", "-q", "--bare", "-b", "main", str(server))
            git(Path(tmp), "clone", "-q", str(server), str(mine))
            git(mine, "switch", "-q", "-C", "main")
            git(mine, "commit", "-q", "--allow-empty", "-m", "start")
            git(mine, "push", "-q", "origin", "main")
            git(mine, "switch", "-q", "-c", "feature/live")
            git(mine, "push", "-q", "origin", "feature/live")

            branch_fn = lambda where: ledger.current_branch(where, mine)  # noqa: E731
            absent_fn = lambda where, br: ledger.remote_branch_absent(where, br, mine)  # noqa: E731

            self.assertTrue(ledger.violations("git push origin --delete feature/gone", known, str(mine), branch_fn, None, absent_fn))
            self.assertTrue(ledger.violations("git push origin :feature/gone", known, str(mine), branch_fn, None, absent_fn))
            self.assertEqual(ledger.violations("git push origin --delete feature/live", known, str(mine), branch_fn, None, absent_fn), [])
            self.assertEqual(ledger.violations("git push origin --delete feature/gone", known, tmp, branch_fn, None, absent_fn), [])

            # Offline / unreachable origin fails open.
            git(mine, "remote", "set-url", "origin", str(Path(tmp) / "missing.git"))
            self.assertEqual(ledger.violations("git push origin --delete feature/gone", known, str(mine), branch_fn, None, absent_fn), [])

    def test_verdicts(self) -> None:
        lesson = ledger.load()[0][0]
        self.assertEqual(retro.verdict(lesson, 10.0, 0.0, 10), "too early")
        self.assertEqual(retro.verdict(lesson, 10.0, 1.0, 5000), "working")
        self.assertEqual(retro.verdict(lesson, 10.0, 8.0, 5000), "not working")
        self.assertEqual(retro.verdict(lesson, 0.0, 0.0, 5000), "quiet")

    def test_the_day_of_the_fix_counts_for_neither_side(self) -> None:
        lesson = next(x for x in ledger.load()[0] if x.id == "broad-git-add")
        first = date.fromisoformat(lesson.since)
        yesterday, same, tomorrow = ((first + timedelta(days=n)).isoformat() + "T12:00:00" for n in (-1, 0, 1))
        stop = "[workflow-guard:broad-git-add] Stage explicit paths"
        rows = [("command", "git add -A", yesterday), ("command", "git add -A", same), ("error", stop, same),
                ("command", "git add -A", tomorrow), *[("command", "git status", tomorrow)] * 999]
        found = [transcripts.Event(kind, text, when, "s") for kind, text, when in rows]
        with mock.patch.object(retro, "all_transcripts", lambda _: [Path("s.jsonl")]), \
                mock.patch.object(retro, "events", lambda _: iter(found)):
            row = retro.measure(14)["lessons"]["broad-git-add"]
        # The stop on the day of the fix must not hide the command that passed a day later.
        self.assertEqual((row["before_per_1000"], row["after_per_1000"], row["stopped"]), (1000.0, 1.0, 1))

    def test_owner_messages_without_a_lesson_are_listed_and_stay_out_of_the_scorecard(self) -> None:
        now = datetime.now(timezone.utc).isoformat()
        found = [transcripts.Event("owner", text, now, "s") for text in
                 ("The rudder has the wrong shape.", "The horn is silent\nafter a restart.")]
        with mock.patch.object(retro, "all_transcripts", lambda _: [Path("s.jsonl")]), \
                mock.patch.object(retro, "events", lambda _: iter(found)):
            self.assertEqual([text for _, text in retro.measure(14)["_owner"]], ["The horn is silent after a restart."])

    def test_committed_scorecard_holds_only_known_fields(self) -> None:
        if not retro.SCORECARD.is_file():
            self.skipTest("no retro yet")
        allowed = {"date", "days", "sessions", "commands", "errors", "owner_messages", "lessons"}
        for review in json.loads(retro.SCORECARD.read_text())["reviews"]:
            self.assertEqual(set(review) - {"host"}, allowed)  # reviews before 2026-12-27 have no host

    def test_skills_and_playbooks_teach_no_command_that_a_guard_stops(self) -> None:
        # merge-behind-main needs a real commit id, which a document cannot have.
        known = [x for x in ledger.load()[0] if x.guard and x.guard.when != "main-moved"]
        pages = [ROOT / "AGENTS.md", ROOT / "docs" / "agent-orchestration.md", *(ROOT / "docs").glob("*-playbook.md"),
                 *(ROOT / "docs" / "wiki").glob("*.md"), *(ROOT / ".opencode" / "skills").glob("*/SKILL.md")]
        self.assertGreater(len(pages), 15)
        for page in pages:
            for block in re.findall(r"^[ \t]*```bash\n(.*?)^[ \t]*```", page.read_text(encoding="utf-8"), re.M | re.S):
                commands = re.sub(r"<[a-z][^<>\n]*>", "X", block)  # `<id>` is a placeholder, not a redirection
                found = ledger.violations(commands, known, None, lambda _: "feature/x")
                self.assertEqual([(x.id, part) for x, part in found], [], page.name)


class HookTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.env = {**os.environ, "IRON_SKIES_WORKFLOW_STATE": str(self.tmp / "state"),
                    "IRON_SKIES_JOBS": str(self.tmp / "jobs"), "CLAUDE_CONFIG_DIR": str(self.tmp / "claude"),
                    "ANTIGRAVITY_CONFIG_DIR": str(self.tmp / "gemini")}
        self.env.pop("IRON_SKIES_NO_REFLECT", None)

    def hook(self, mode: str, data: object, client: str | None = None) -> subprocess.CompletedProcess[str]:
        text = data if isinstance(data, str) else json.dumps(data)
        cmd = [sys.executable, str(WORKFLOW / "hook.py")]
        if client:
            cmd += ["--client", client]
        cmd.append(mode)
        return subprocess.run(cmd, input=text, capture_output=True, text=True, env=self.env)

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

    def test_agy_pretool_denies_and_allows(self) -> None:
        p = self.hook("pretool", {"cwd": "/", "toolCall": {"name": "run_command", "args": {"CommandLine": "git add -A"}}},
                      client="agy")
        self.assertEqual(p.returncode, 0, p.stderr)
        out = json.loads(p.stdout)
        self.assertEqual(out["decision"], "deny")
        self.assertIn("[workflow-guard:broad-git-add]", out["reason"])
        allow = self.hook("pretool", {"cwd": "/", "toolCall": {"name": "run_command", "args": {"CommandLine": "git status"}}})
        self.assertEqual(json.loads(allow.stdout), {"decision": "allow"})

    def test_agy_broken_hook_never_blocks(self) -> None:
        for mode, expected in (("pretool", {"decision": "allow"}), ("session-start", {}), ("stop", {})):
            p = self.hook(mode, "not json", client="agy")
            self.assertEqual((p.returncode, json.loads(p.stdout)), (0, expected), mode)

    def test_agy_hooks_json_schema_and_missing_script_fallback(self) -> None:
        cfg = json.loads((ROOT / ".agents" / "hooks.json").read_text())
        wf = cfg["iron-skies-workflow"]
        self.assertEqual(wf["PreToolUse"][0]["matcher"], "run_command")
        commands = [
            (wf["PreToolUse"][0]["hooks"][0]["command"], {"decision": "allow"}),
            (wf["SessionStart"][0]["command"], {}),
            (wf["Stop"][0]["command"], {}),
        ]
        subdir = self.tmp / "fake" / ".agents"
        subdir.mkdir(parents=True)
        for command, expected in commands:
            p = subprocess.run(["sh", "-c", command], input="{}", cwd=subdir,
                               capture_output=True, text=True, env=self.env)
            self.assertEqual((p.returncode, json.loads(p.stdout)), (0, expected), command)

    def test_agy_session_start_and_stop_reflection(self) -> None:
        path = self.tmp / "agy.jsonl"
        path.write_text("")
        start = self.hook("session-start", {"conversationId": "c1", "transcriptPath": str(path)}, client="agy")
        self.assertEqual(start.returncode, 0, start.stderr)
        start_out = json.loads(start.stdout)
        if start_out:
            self.assertIn("systemMessage", start_out["injectSteps"][0])
        rows = [
            _agy_planner(("edit_file", {"Path": "/workspace/iron-skies/tools/a.py"})),
            _agy_generic("Created At: 2026-12-25T10:00:00Z\nCommand exited with code 1.\nboom", exit_code=1),
            _agy_generic(status="ERROR", error="bad edit"),
            _agy_generic(content="[workflow-guard:broad-git-add] blocked"),
        ]
        path.write_text("".join(rows))
        base = {"conversationId": "c1", "transcriptPath": str(path), "fullyIdle": True,
                "continuationActive": False, "terminationReason": "NO_TOOL_CALL"}
        for blocked_case in ({"continuationActive": True}, {"fullyIdle": False}, {"terminationReason": "USER_CANCELED"}):
            p = self.hook("stop", {**base, **blocked_case}, client="agy")
            self.assertEqual(json.loads(p.stdout), {}, str(blocked_case))
        p = self.hook("stop", base, client="agy")
        out = json.loads(p.stdout)
        self.assertEqual(out["decision"], "continue")
        self.assertIn("Automatic reflection", out["reason"])
        self.assertIn("guard broad-git-add", out["reason"])
        p2 = self.hook("stop", base, client="agy")
        self.assertEqual(json.loads(p2.stdout), {}, "asked twice for the same friction")

    def test_stop_checks_unrebuilt_owner_checkout_after_pr_merge(self) -> None:
        import hook as wf_hook

        def git(where: Path, *args: str) -> str:
            identity = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
            return subprocess.run(["git", "-C", str(where), *identity, *args], check=True, text=True,
                                  capture_output=True).stdout.strip()

        repo = self.tmp / "repo"
        repo.mkdir()
        git(repo, "init", "-q", "-b", "main")
        git(repo, "commit", "-q", "--allow-empty", "-m", "base")
        git(repo, "switch", "-q", "-c", "feature/x")
        git(repo, "commit", "-q", "--allow-empty", "-m", "pr work")
        pr_sha = git(repo, "rev-parse", "HEAD")
        git(repo, "switch", "-q", "main")

        tr = self.tmp / "merge.jsonl"
        tr.write_text(
            _bash(f"gh pr merge 42 --merge --match-head-commit {pr_sha}")
            + _bash(f"gh pr merge 9 -R other/iron-skies-tools --merge --match-head-commit {'a' * 40}")
            + _bash(f"gh pr merge 43 --merge --match-head-commit {'b' * 40}")
            + _error("[workflow-guard:merge-behind-main] blocked")
        )
        self.assertEqual(wf_hook.merged_pr_shas(tr, 0), [pr_sha])
        issues = wf_hook.checkout_merge_issues([pr_sha], checkout=repo)
        self.assertTrue(any(pr_sha[:9] in x for x in issues), issues)

        git(repo, "merge", "-q", "--no-edit", "feature/x")
        issues_after = wf_hook.checkout_merge_issues([pr_sha], checkout=repo)
        self.assertFalse(any(pr_sha[:9] in x for x in issues_after), issues_after)

        # End-to-end stop() prompts once when a session ran `gh pr merge` and the checkout is not rebuilt.
        merge_only = self.tmp / "merge-only.jsonl"
        merge_only.write_text(_bash(f"gh pr merge 42 --merge --match-head-commit {pr_sha}"))
        buf = io.StringIO()
        with (mock.patch.object(wf_hook, "checkout_merge_issues", return_value=[f"HEAD does not include merged commit {pr_sha[:9]}"]),
              mock.patch.object(retro, "STATE_DIR", self.tmp / "state"),
              mock.patch.object(retro, "due_reason", return_value=""),
              contextlib.redirect_stdout(buf)):
            wf_hook.stop({"session_id": "m1", "transcript_path": str(merge_only)})
            first = json.loads(buf.getvalue())
            self.assertEqual(first["decision"], "block")
            self.assertIn("owner's checkout is not rebuilt", first["reason"])
            buf.truncate(0)
            buf.seek(0)
            wf_hook.stop({"session_id": "m1", "transcript_path": str(merge_only)})
            self.assertEqual(buf.getvalue(), "", "asked twice about the same unrebuilt merge")
            # A second PR merged later in the same session triggers a fresh checkout check.
            sha2 = "c" * 40
            merge_only.write_text(
                _bash(f"gh pr merge 42 --merge --match-head-commit {pr_sha}")
                + _bash(f"gh pr merge 43 --merge --match-head-commit {sha2}")
            )
            wf_hook.stop({"session_id": "m1", "transcript_path": str(merge_only)})
            second = json.loads(buf.getvalue())
            self.assertEqual(second["decision"], "block")
            self.assertIn("owner's checkout is not rebuilt", second["reason"])

    def test_checkout_merge_issues_checks_live_remote_main_even_when_unfetched(self) -> None:
        import hook as wf_hook

        def git(where: Path, *args: str) -> str:
            identity = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
            return subprocess.run(["git", "-C", str(where), *identity, *args], check=True, text=True,
                                  capture_output=True).stdout.strip()

        server, mine, other = (self.tmp / n for n in ("srv.git", "mine", "other"))
        git(self.tmp, "init", "-q", "--bare", "-b", "main", str(server))
        for clone in (mine, other):
            git(self.tmp, "clone", "-q", str(server), str(clone))
        git(mine, "switch", "-q", "-C", "main")
        git(mine, "commit", "-q", "--allow-empty", "-m", "base")
        git(mine, "push", "-q", "origin", "main")

        # Another worker merges a commit to origin/main; mine has not fetched yet.
        git(other, "pull", "-q", "origin", "main")
        git(other, "commit", "-q", "--allow-empty", "-m", "worker pr")
        remote_sha = git(other, "rev-parse", "HEAD")
        git(other, "push", "-q", "origin", "HEAD:main")
        self.assertEqual(git(mine, "rev-list", "--count", "HEAD..origin/main"), "0")

        issues = wf_hook.checkout_merge_issues([], checkout=mine)
        self.assertTrue(any(remote_sha[:9] in x for x in issues), issues)

        git(mine, "pull", "-q", "--ff-only")
        issues_synced = wf_hook.checkout_merge_issues([], checkout=mine)
        self.assertFalse(any(remote_sha[:9] in x for x in issues_synced), issues_synced)

        # Unreachable remote fails open without crashing.
        git(mine, "remote", "set-url", "origin", str(self.tmp / "missing.git"))
        issues_offline = wf_hook.checkout_merge_issues([], checkout=mine)
        self.assertFalse(any("GitHub origin/main" in x for x in issues_offline), issues_offline)

    def test_stop_checks_unrebuilt_owner_checkout_after_swarm_session(self) -> None:
        import hook as wf_hook

        swarm_tr = self.tmp / "swarm.jsonl"
        swarm_tr.write_text(_agy_planner(("swarm", {"action": "add", "name": "worker-1"})))
        buf = io.StringIO()
        with (mock.patch.object(wf_hook, "checkout_merge_issues", return_value=["on branch 'feature/other' (not main)", "2 commits behind origin/main"]),
              mock.patch.object(retro, "STATE_DIR", self.tmp / "state"),
              mock.patch.object(retro, "due_reason", return_value=""),
              contextlib.redirect_stdout(buf)):
            wf_hook.stop({"conversationId": "sw1", "transcriptPath": str(swarm_tr),
                          "fullyIdle": True, "continuationActive": False, "terminationReason": "NO_TOOL_CALL"},
                         client="agy")
            first = json.loads(buf.getvalue())
            self.assertEqual(first["decision"], "continue")
            self.assertIn("swarm session finished", first["reason"])
            self.assertIn("on branch 'feature/other' (not main)", first["reason"])
            buf.truncate(0)
            buf.seek(0)
            wf_hook.stop({"conversationId": "sw1", "transcriptPath": str(swarm_tr),
                          "fullyIdle": True, "continuationActive": False, "terminationReason": "NO_TOOL_CALL"},
                         client="agy")
            self.assertEqual(json.loads(buf.getvalue()), {}, "asked twice about the same swarm checkout state")


class TranscriptTests(unittest.TestCase):
    def test_owner_text_leaves_out_generated_messages(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.jsonl"
            path.write_text(
                _row("user", "<system-reminder>x</system-reminder>real words")
                + _row("user", "This session is being continued from")
                + _row("user", "Background (from the session that started this one): stale summary")
                + _row("user", "meta", isMeta=True)
                + _row("user", '<pasted_content id="1">is it stale?</pasted_content>')
                + "broken line\n")
            self.assertEqual([e.text for e in transcripts.events(path)], ["real words"])

    def test_owner_finds_defect_detects_position_and_shape_reports(self) -> None:
        lessons, _ = ledger.load()
        for msg in (
            "The instrument panel is placed too high and the pilot position may be wrong.",
            "The 3D model sports unexpected shapes around the fuselage.",
            "This fighter has a distorted nose and the wrong shape of the tail.",
            "I still don't see any change in the output.",
            "The wheels turn at a strange angle.",
            "When flying online I noticed heavy shaking of the view.",
            "In game it looks like two separate levers, that would not work.",
            "Other players are moving in steps.",
            "Look at the photo of the tail wheel. Our version is straight.",
            "The dashboard distance may be too close to the seat.",
            "The forward view is obstructed by the cowling from a too high position.",
            "The tracers are very difficult to see and too hard to be useful in daylight.",
            "Fix the following problems: the scout has no pilot position and protruding wing panels.",
            "There are strange metal plates hanging in the air beside the canopy.",
        ):
            self.assertIn("owner-finds-defect", retro.lesson_hits("owner", msg, lessons), msg)
        for routine in (
            "Merge PR 42 and rebuild my checkout.",
            "Pull main and create a new release.",
            "Check the gun arcs on every bomber.",
            "Measure the performance, the goal is a game without stuttering.",
            "See the two images and tell me which effects the second one uses.",
            "Muzzle flashes should stay subtle in daylight where sunlight makes it hard to see flames.",
        ):
            self.assertNotIn("owner-finds-defect", retro.lesson_hits("owner", routine, lessons), routine)

    def test_antigravity_transcript_events_and_project_filter(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = Path("/workspace/iron-skies")
            brain = root / "antigravity" / "brain"

            def make_conv(cid: str, *rows: str) -> Path:
                p = brain / cid / ".system_generated" / "logs" / "transcript.jsonl"
                p.parent.mkdir(parents=True)
                p.write_text("".join(rows))
                return p

            main_p = make_conv(
                "conv-main",
                _agy_user("Is the game rebuilt so I can run it?"),
                _agy_planner(("run_command", {"CommandLine": "git status"}),
                             ("edit_file", {"Path": f"{project}/tools/a.py"}),
                             ("read_file", {"Path": f"{project}/README.md"})),
                _agy_generic("Created At: t\nCompleted At: t\nCommand exited with code 2.\nfail line", exit_code=2),
            )
            wt_p = make_conv(
                "conv-wt",
                _agy_user("You are a worker on branch feature/x.\nIs it rebuilt?"),
                _agy_planner(("run_command", {"CommandLine": f"cd {project}-wt/lane && git status"})),
            )
            sub_p = make_conv(
                "conv-sub",
                json.dumps({"type": "SYSTEM_MESSAGE", "source": "SYSTEM", "content": f"Working in {project}/tools"}) + "\n",
                _agy_planner(("run_command", {"CommandLine": "git status"})),
            )
            paren_p = make_conv(
                "conv-paren",
                json.dumps({"type": "SYSTEM_MESSAGE", "source": "SYSTEM", "content": f"Worker in ({project})."}) + "\n",
                _agy_planner(("run_command", {"CommandLine": "git status"})),
            )
            swarm_p = make_conv(
                "conv-swarm",
                json.dumps({"type": "SYSTEM_MESSAGE", "source": "SYSTEM",
                            "content": f"Worktree {root}/antigravity/worktrees/conv-1/swarm-clouds-abc123-{project.name}/docs/a.md"}) + "\n",
                _agy_planner(("run_command", {"CommandLine": "git status"})),
            )
            make_conv(
                "conv-site",
                _agy_user("Update website"),
                _agy_planner(("read_file", {"Path": f"{project}-website/index.html"})),
            )
            make_conv(
                "conv-site-swarm",
                json.dumps({"type": "SYSTEM_MESSAGE", "source": "SYSTEM",
                            "content": f"Worktree {root}/antigravity/worktrees/conv-1/swarm-site-abc123-{project.name}-website/index.html"}) + "\n",
                _agy_planner(("run_command", {"CommandLine": "git status"})),
            )
            make_conv(
                "conv-domain",
                _agy_user(f"Check {project}.net links"),
            )

            evs = list(transcripts.events(main_p))
            self.assertEqual([(e.kind, e.text, e.session) for e in evs], [
                ("owner", "Is the game rebuilt so I can run it?", "conv-main"),
                ("command", "git status", "conv-main"),
                ("edit", f"{project}/tools/a.py", "conv-main"),
                ("tool", "read_file", "conv-main"),
                ("error", "Command exited with code 2.\nfail line", "conv-main"),
            ])
            self.assertEqual([e.kind for e in transcripts.events(wt_p)], ["command"], "worker briefs are not owner messages")
            self.assertFalse(transcripts.is_subagent(main_p))
            self.assertTrue(transcripts.is_subagent(sub_p))

            old_claude = os.environ.get("CLAUDE_CONFIG_DIR")
            old_agy = os.environ.get("ANTIGRAVITY_CONFIG_DIR")
            os.environ["CLAUDE_CONFIG_DIR"] = str(root / "empty-claude")
            os.environ["ANTIGRAVITY_CONFIG_DIR"] = str(root)
            try:
                found = transcripts.all_transcripts(project)
            finally:
                if old_claude is None:
                    os.environ.pop("CLAUDE_CONFIG_DIR", None)
                else:
                    os.environ["CLAUDE_CONFIG_DIR"] = old_claude
                if old_agy is None:
                    os.environ.pop("ANTIGRAVITY_CONFIG_DIR", None)
                else:
                    os.environ["ANTIGRAVITY_CONFIG_DIR"] = old_agy
            self.assertEqual(set(found), {main_p, wt_p, sub_p, paren_p, swarm_p})

    def test_printing_the_ledger_is_not_an_occurrence(self) -> None:
        lessons, _ = ledger.load()
        self.assertEqual(retro.lesson_hits("error", "bash: nvidia-smi: command not found", lessons),
                         ["nvidia-tools-on-amd"])
        self.assertEqual(retro.lesson_hits("error", ledger.LEDGER.read_text(encoding="utf-8"), lessons), [])

    def test_sessions_and_gates_of_every_worktree_are_read(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            project = root / "iron-skies"
            places = [project, root / "iron-skies-wt" / "lane", project / ".claude" / "worktrees" / "app-1"]
            other = root / "iron-skies-website"
            projects = root / "claude" / "projects"
            for place in [*places, other]:
                folder = projects / transcripts.transcript_dir(place).name
                folder.mkdir(parents=True)
                (folder / "s.jsonl").write_text(_bash("git status"))
                run = place / "build" / "gates" / "20261226-000000"
                run.mkdir(parents=True)
                (run / "summary.tsv").write_text("python\tFAIL\texit=1 Ran 9 tests\t20\n")
                (run / "python.log").write_text("FAIL: test_a (test_x.SomeTests.test_a)\nRan 9 tests\n")
            agy_wt = root / "agy" / "antigravity" / "worktrees" / "conv-1" / f"swarm-clouds-a1b2-{project.name}"
            agy_other = root / "agy" / "antigravity" / "worktrees" / "conv-1" / f"swarm-site-a1b2-{project.name}-website"
            for place in (agy_wt, agy_other):
                run = place / "build" / "gates" / "20261229-000000"
                run.mkdir(parents=True)
                (run / "summary.tsv").write_text("python\tFAIL\texit=1 Ran 9 tests\t20\n")
                (run / "python.log").write_text("FAIL: test_a (test_x.SomeTests.test_a)\nRan 9 tests\n")
            (root / "agy" / "antigravity" / "brain").mkdir(parents=True)
            env = {"CLAUDE_CONFIG_DIR": str(root / "claude"), "ANTIGRAVITY_CONFIG_DIR": str(root / "agy")}
            with mock.patch.dict(os.environ, env), mock.patch.object(retro, "main_checkout", lambda: project):
                self.assertEqual(len(transcripts.all_transcripts(project)), len(places))
                checks, tests = retro.gate_health(14)
            self.assertEqual(checks, [("python", len(places) + 1, len(places) + 1, 20.0)])
            self.assertEqual([(n, name) for n, _, name in tests], [(len(places) + 1, "SomeTests.test_a")])

    def test_agy_truncated_command_decoding_and_guard_read_file_filter(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "agy-trunc.jsonl"
            trunc_cmd = '"cd /repo && python3 - <<\'PY\'\\nprint(\\"hi\\")\\nPY\\n\\u00\n<truncated 42 bytes>'
            planner = json.dumps({
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-25T10:00:00Z",
                "tool_calls": [{"name": "run_command", "args": {"CommandLine": trunc_cmd}}],
            }) + "\n"
            # Reading source files that mention GUARD_TAG must not be classified as a guard denial.
            read_source = _agy_generic(
                "Created At: t\nCompleted At: t\nShowing lines 1-20 of 20\n"
                'GUARD_TAG = "[workflow-guard:"\n[workflow-guard:broad-git-add] blocked',
                status="DONE",
            )
            grep_ok = _agy_generic(
                'Created At: t\n[workflow-guard:broad-git-add] matched in test file',
                status="DONE",
                exit_code=0,
            )
            real_deny = _agy_generic(
                "Created At: t\nHook denied: [workflow-guard:broad-git-add] Stage explicit paths",
                status="DONE",
            )
            ext_deny = _agy_generic(
                "Created At: t\ntool call denied by pre-tool hook: [ext-guard:godot-owner-profile] Run Godot with an absolute XDG_DATA_HOME",
                status="DONE",
            )
            cmd_ok = _agy_generic(
                "Created At: t\nCompleted At: t\nCommand exited with code 0.\n\nCommand output:\nall good",
                status="DONE",
            )
            cmd_fail = _agy_generic(
                "Created At: t\nCompleted At: t\nCommand exited with code 1.\n\nCommand output:\nerror: unable to delete 'feature/x': remote ref does not exist",
                status="DONE",
            )
            read_exit_text = _agy_generic(
                "Created At: t\nShowing lines 1-5 of 5\nCommand exited with code 1.\nnot an error",
                status="DONE",
            )
            path.write_text(planner + read_source + grep_ok + real_deny + ext_deny + cmd_ok + cmd_fail + read_exit_text)
            evs = list(transcripts.events(path))
            self.assertEqual([e.kind for e in evs], ["command", "error", "error", "error"])
            self.assertTrue(evs[0].text.startswith("cd /repo && python3 - <<'PY'\nprint(\"hi\")\nPY\n"))
            self.assertIn("[workflow-guard:broad-git-add]", evs[1].text)
            self.assertEqual(transcripts.GUARD_ID_RE.search(evs[2].text).group(1), "godot-owner-profile")
            self.assertIn("remote ref does not exist", evs[3].text)

    def test_agy_background_task_and_truncated_failures(self) -> None:
        def sys_msg(body: str) -> str:
            return json.dumps({
                "type": "SYSTEM_MESSAGE",
                "source": "SYSTEM",
                "created_at": "2026-12-29T20:00:00Z",
                "content": f"<SYSTEM_MESSAGE>\n[Message] content={body}\n</SYSTEM_MESSAGE>",
            }) + "\n"

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "agy-bg.jsonl"
            bg_fail = sys_msg(
                'Task id "c/task-1" finished with result:\n'
                "Duration: 2m48s\n"
                "Command exited with code 1.\n\n"
                "Command output:\n"
                "GATE FAILED — 1 of 15 check(s) failed, logs: /tmp/a/b\n\n"
                "Log: file:///tmp/task-1.log"
            )
            bg_trunc_fail = sys_msg(
                'Task id "c/task-2" finished with result:\n'
                "The tool's output was truncated due to being too long. You can find the full output in a file at file:///tmp/out.txt.\n\n"
                "Here is a preview with the middle of the output truncated:\n"
                "Command exited with code 2.\n\n"
                "Command output:\n"
                "fatal: merge conflict\n\n"
                "Log: file:///tmp/task-2.log"
            )
            bg_ok_with_fail_text = sys_msg(
                'Task id "c/task-3" finished with result:\n'
                "Duration: 4s\n"
                "Command exited with code 0.\n\n"
                "Command output:\n"
                "Command exited with code 1.\n"
                "Log: file:///tmp/task-3.log"
            )
            bg_canceled = sys_msg(
                'Task id "c/task-4" was canceled with result:\n'
                "Tool execution was canceled\n"
                "Log: file:///tmp/task-4.log"
            )
            generic_trunc_fail = _agy_generic(
                "Created At: t\nCompleted At: t\n"
                "The tool's output was truncated due to being too long.\n\n"
                "Here is a preview with the middle of the output truncated:\n"
                "Command exited with code 1.\n\n"
                "Command output:\n"
                "error CS0103: missing symbol",
                status="DONE",
            )
            path.write_text(bg_fail + bg_trunc_fail + bg_ok_with_fail_text + bg_canceled + generic_trunc_fail)
            evs = list(transcripts.events(path))
            self.assertEqual([e.kind for e in evs], ["error", "error", "error"])
            self.assertEqual(retro.signature(evs[0].text), "GATE FAILED — N of N check(s) failed, logs: <path>")
            self.assertEqual(retro.signature(evs[1].text), "fatal: merge conflict")
            self.assertEqual(retro.signature(evs[2].text), "error CSN: missing symbol")

    def test_retro_signature_skips_xunit_header_and_scorecard_fallback(self) -> None:
        err = (
            "  Failed Foo.Bar [10 ms]\n"
            "  Error Message:\n"
            "   Assert.Equal() Failure: expected 0\n"
            "  Stack Trace:\n"
            "     at Foo.Bar() in /a/b/c.cs:line 10\n"
        )
        self.assertNotEqual(retro.signature(err), "Error Message:")
        self.assertIn("Assert.Equal", retro.signature(err))
        with tempfile.TemporaryDirectory() as tmp:
            card = Path(tmp) / "scorecard.json"
            card.write_text(json.dumps({"reviews": [{"date": "2026-12-25", "days": 28}]}))
            ts = retro._scorecard_last_ts(card)
            self.assertGreater(ts, 1_700_000_000)

            old_card = retro.SCORECARD
            old_measure = retro.measure
            old_write = retro._write
            old_state = retro.STATE_DIR
            retro.SCORECARD = card
            retro.STATE_DIR = Path(tmp) / "state"
            retro.measure = lambda days: {
                "date": "2026-12-25", "days": days, "sessions": 1, "commands": 10,
                "errors": 0, "owner_messages": 0, "lessons": {}, "_groups": [],
            }
            retro._write = lambda _name, _data: None
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    retro.cmd_finish(type("Args", (), {"days": 14})())
                    reviews = json.loads(card.read_text())["reviews"]
                    self.assertEqual([(r["date"], r["days"]) for r in reviews],
                                     [("2026-12-25", 28), ("2026-12-25", 14)])
                    # Re-running the same (date, days) is idempotent.
                    retro.cmd_finish(type("Args", (), {"days": 14})())
                    reviews2 = json.loads(card.read_text())["reviews"]
                    self.assertEqual(len(reviews2), 2)
                    # The review of another host from the same day stays.
                    card.write_text(json.dumps({"reviews": [{**reviews2[1], "host": "elsewhere"}]}))
                    retro.cmd_finish(type("Args", (), {"days": 14})())
                    self.assertEqual(len(json.loads(card.read_text())["reviews"]), 2)
            finally:
                retro.SCORECARD = old_card
                retro.measure = old_measure
                retro._write = old_write
                retro.STATE_DIR = old_state


    def test_number_collision_ignores_unit_test_fixture_warning(self) -> None:
        lessons, _ = ledger.load()
        synthetic = "..WARN docs/specs/0002-b.md [duplicate-number]: 0002 is also 0002-a.md\n"
        real = "WARN docs/specs/0147-b.md [duplicate-number]: 0147 is also 0147-a.md\n"
        self.assertNotIn("number-collision", retro.lesson_hits("error", synthetic, lessons))
        self.assertIn("number-collision", retro.lesson_hits("error", real, lessons))

    def test_owner_finds_defect_catches_join_and_crash_reports(self) -> None:
        lessons, _ = ledger.load()
        self.assertIn("owner-finds-defect", retro.lesson_hits("owner", "I can't join the match after switching", lessons))
        self.assertIn("owner-finds-defect", retro.lesson_hits("owner", "Why can't I join our server right now?", lessons))
        self.assertIn("owner-finds-defect", retro.lesson_hits("owner", "The flap surface is most likely too low and shows internal structure.", lessons))
        self.assertIn("owner-finds-defect", retro.lesson_hits("owner", "The aircraft had poor stability in online flight.", lessons))
        self.assertIn("owner-finds-defect", retro.lesson_hits("owner", "Something must be missing and the sortie ended on its own.", lessons))
        self.assertIn("owner-finds-defect", retro.lesson_hits("owner", "Water looks like a repeating generic pattern, it is too regular.", lessons))
        self.assertIn("owner-finds-defect", retro.lesson_hits("owner", "Half the coast looks under sea level and I noticed terrible stuttering.", lessons))
        self.assertIn("owner-finds-defect", retro.lesson_hits("owner", "I experienced occasional stuttering on my last flight.", lessons))
        self.assertIn("owner-finds-defect", retro.lesson_hits("owner", "There is a wire on the wing that doesn't bellong there.", lessons))
        self.assertIn("owner-finds-defect", retro.lesson_hits("owner", "The next attempt crashes the game", lessons))
        self.assertIn("owner-finds-defect", retro.lesson_hits("owner", "the game crashed on startup", lessons))
        self.assertNotIn("owner-finds-defect", retro.lesson_hits("owner", "Pull latest versions and rebuild", lessons))
        self.assertNotIn("owner-finds-defect", retro.lesson_hits("owner", "Release a new version", lessons))
        self.assertIn("owner-asks-for-status", retro.lesson_hits("owner", "Are you stuck on that step?", lessons))
        self.assertIn("owner-asks-for-status", retro.lesson_hits("owner", "It is taking quite long, isn't it?", lessons))
        self.assertIn("stale-artifact", retro.lesson_hits("owner", "Did you reimport the assets after merging?", lessons))

    def test_raw_git_worktree_add_stopped_in_this_repo_only(self) -> None:
        def git(where: Path, *args: str) -> str:
            identity = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
            return subprocess.run(["git", "-C", str(where), *identity, *args], check=True, text=True,
                                  capture_output=True).stdout.strip()

        known = [x for x in ledger.load()[0] if x.id == "raw-git-worktree-add"]
        with tempfile.TemporaryDirectory() as tmp:
            mine, other = Path(tmp) / "mine", Path(tmp) / "other"
            for repo in (mine, other):
                repo.mkdir()
                git(repo, "init", "-q", "-b", "main")
                git(repo, "commit", "-q", "--allow-empty", "-m", "start")
            branch_fn = lambda where: ledger.current_branch(where, mine)  # noqa: E731
            self.assertTrue(ledger.violations("git worktree add -b feature/x ../wt main", known, str(mine), branch_fn))
            self.assertTrue(ledger.violations(f"git -C {mine} worktree add -b feature/x ../wt main", known, str(other), branch_fn))
            self.assertEqual(ledger.violations("git worktree add --detach ../wt HEAD", known, str(mine), branch_fn), [])
            self.assertEqual(ledger.violations("git worktree add -b feature/x ../wt main", known, str(other), branch_fn), [])
            self.assertEqual(ledger.violations(f"git -C {other} worktree add -b feature/x ../wt main", known, str(mine), branch_fn), [])
            self.assertEqual(ledger.violations("tools/new_worktree.sh lane feature/x --no-photos", known, str(mine), branch_fn), [])

    def test_new_retro_guards_match_nested_and_heredoc_cases(self) -> None:
        known = {x.id: [x] for x in ledger.load()[0]}
        nested_heredoc = (
            "flock -w 1800 /tmp/iron-skies-blender.lock timeout 600 bash -e -c '\n"
            "python3 - <<PY\n"
            'print(f"x={d.get(\\"k\\")}")\n'
            "PY\n'"
        )
        self.assertTrue(ledger.violations(nested_heredoc, known["inline-python-quote-escape"]))
        self.assertTrue(ledger.violations(
            "flock /tmp/l blender -b --python tools/blender/build_yak3.py --python-exit-code 1",
            known["blender-missing-exit-code"],
        ))
        self.assertEqual(ledger.violations(
            "flock /tmp/l blender -b --python-exit-code 1 --python tools/blender/build_yak3.py",
            known["blender-missing-exit-code"],
        ), [])
        self.assertTrue(ledger.violations(
            "python3 - <<'PY'\nimport csv\nrows = list(csv.DictReader(open('run.csv')))\nprint(rows[0]['frame_ms'])\nPY",
            known["pacing-trace-csv-header"],
        ))
        self.assertEqual(ledger.violations(
            "python3 - <<'PY'\nimport csv\nwith open('run.csv') as f:\n    rows = list(csv.DictReader(l for l in f if not l.startswith('#')))\nprint(rows[0]['frame_ms'])\nPY",
            known["pacing-trace-csv-header"],
        ), [])


if __name__ == "__main__":
    unittest.main()
