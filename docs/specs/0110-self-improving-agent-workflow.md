# 0110 — Self-improving agent workflow

**Status:** done
**Updated:** 2026-12-25
**Area:** tools, docs, workflow

> **Related:** [ADR-0060](../adr/0060-self-improving-agent-workflow.md), [workflow page](../wiki/agent-workflow-loop.md)

## Goal

Known mistakes cannot repeat, new ones are noticed without the owner, and the workflow changes itself by measurement.

## Baseline (28 days before the change, per 1,000 Bash commands)

| Mistake | Rate |
| --- | --- |
| Direct push to `main` (allowed until 2026-12-24) | 40.6 |
| `pgrep -f` / `pkill -f` that matches its own shell | 33.0 |
| `git commit -a` | 26.8 |
| Godot without an isolated profile | 21.4 |
| Wait loop on a process name | 10.2 |
| Gate exit code lost in a pipe | 10.1 |
| `git add` of the whole tree | 3.7 |
| Installed terrain deleted | 2.2 |

## Steps

- [x] Lessons ledger, command parser and guard; replayed over all past commands
- [x] Hooks: guard, session start, reflection; tested in live headless sessions
- [x] Retro with before/after rates, new error groups, gate health and failing tests with last-seen dates
- [x] Job runner by PID; status from Git and disk; documents that taught the old way corrected
- [x] Closed-loop referee with cockpit-geometry, frame-time and allocation loops. Real run on `mosquito-fb6` (38 s a step): start
  0 defects; an edit without effect was refused as stale; a harmful edit (defects 0 -> 2) was reverted
- [x] Skills `workflow-retro` and `closed-loop`; Claude Code sees all repository skills through `.claude/skills`
- [x] Antigravity hooks (`.agents/hooks.json`) and transcript parsing (`tools/workflow/transcripts.py`) wired to the same lessons ledger and retro

## Remaining work

- The first retro (about 2027-01-01) gives the first after-rates; until then every verdict is "too early".
- The frame-time loop is not run yet: it opens game windows, so it needs a time when the owner is away.
- If `opencode` workers repeat guarded mistakes, give them the same guard through their own hooks.
- No cockpit metric finds a part that cuts through the instrument panel; a blind reviewer found one in a kept step
  (2026-12-25). Until there is a metric, the review step of the `closed-loop` skill is the only check.
