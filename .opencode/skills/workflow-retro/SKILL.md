---
name: workflow-retro
description: Evaluate how the agent workflow of this repository performs and improve it - measure every lesson before and after its fix, find new causes of friction, change guards, tools, skills and docs, and merge the result. Use when the Stop or SessionStart hook says a retro is due, when the owner asks what hinders the work or what to improve, or after a session with repeated mistakes.
---

# Workflow retro

Read [`docs/wiki/agent-workflow-loop.md`](../../../docs/wiki/agent-workflow-loop.md) first: it holds the
limits of what this skill may change.

1. **Claim:** `python3 tools/workflow/retro.py begin`. Exit 1 means another session is on it: stop.
2. **Worktree:** `tools/new_worktree.sh workflow-retro feature/workflow-retro-<date> --no-photos`. Work there.
3. **Measure:** `python3 tools/workflow/retro.py report`. It prints private session details: never copy its
   text into the repository, a commit or a pull request (the repository is public).
4. **Decide, at most five changes, largest effect first.** Look at *last seen* before you fix anything: a
   problem that stopped by itself needs nothing.

   | Finding | Action |
   | --- | --- |
   | Lesson "not working" | Move it up a stage: doc -> tool -> guard or gate. Do not reword the same rule. |
   | Lesson "working" or "too early" | Leave it alone. |
   | Lesson "quiet" for three reviews, stage doc | Retire it: delete the text and add a `[[retired]]` entry. |
   | Guard stops the same command often | Agents do not know the better way: fix the skill or doc that teaches the old one. |
   | Guard stopped a correct command | Narrow the rule and add the command to `allow`. |
   | New group or note seen in two sessions or more | New lesson with a guard or a `detect` rule. |
   | Owner reports a defect and no lesson matches the message | Widen the `detect` rule first: the rate was too low. |
   | One-off | Drop it. |
   | Gate check or test that fails and then passes | Fix the cause of the flake. Never loosen the test. |

5. **Prove it:** every new guard needs `block` and `allow` examples; run
   `python3 tools/workflow/retro.py check` and `python3 -m unittest tests/python/test_workflow_guard.py`.
6. **Close:** `python3 tools/workflow/retro.py finish` writes `tools/workflow/scorecard.json`. Commit it with the
   changes, run `tools/run_gates.sh --changed origin/main`, open the pull request and merge it when green.
   In the owner's checkout run `git pull --ff-only`, then remove the worktree.
7. **Report** in five lines or fewer: what worked, what did not, what changed, what needs the owner.

No change is a valid result. Then run `finish`, and still merge the scorecard: it is the memory of the trend.
