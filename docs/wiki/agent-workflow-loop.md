---
updated: 2026-12-25
covers:
  - "tools/workflow/**"
  - ".claude/**"
  - ".agents/hooks.json"
  - ".opencode/skills/**"
  - "tools/orchestration/**"
  - "docs/agent-orchestration.md"
related_adrs:
  - "0060"
related_specs:
  - "0110"
---

# Agent Workflow Loop

How the repository learns from its own work: mistakes become measured lessons, and lessons that do not
work are replaced. Owner, 2026-12-25: agents evaluate the workflow and change it themselves; the owner does
not review each change.

## The cycle

| Step | What happens | Where |
| --- | --- | --- |
| Prevent | A shell command that repeats a known mistake is stopped, with the better way in the message | `hook.py pretool`, rules in `lessons.toml` |
| Notice | At the end of a turn with enough friction the agent is asked once to reflect and to write notes | `hook.py stop`, `retro.py note` |
| Evaluate | Weekly, or after 8 sessions or 8 notes, a session runs the retro on all transcripts | skill `workflow-retro`, `retro.py report` |
| Change | Lessons that fail move up a stage; new ones get a rule; dead ones retire | pull request, merged when green |
| Remember | Rates per 1,000 commands, before and after each fix | `tools/workflow/scorecard.json` |

A lesson has a stage: **doc** (text), **tool** (the right way is the easy way), **guard** or **gate** (the wrong
way is impossible). Text that did not help is not rewritten, it moves up.

## Non-Negotiable Invariants

- **What the loop may change alone:** lessons, guards, hooks, skills, wiki pages, `tools/workflow/`,
  `tools/orchestration/`, loop definitions, and workflow text in `AGENTS.md` and `docs/agent-orchestration.md`.
- **What it may never change alone:** permission settings, the list "What needs the owner" in
  [`agent-orchestration.md`](../agent-orchestration.md), licensing, privacy and content rules, gate thresholds,
  tests and goldens to make something pass, and this list.
- **Transcripts are private, the repository is public.** Commit counts and causes, never quotes, paths of
  private files or owner messages.
- **Hooks fail open.** A hook that crashes or is missing must let the session go on. `python3 <missing file>`
  exits with 2, and Claude Code reads 2 as "block": `.claude/settings.json` and `.agents/hooks.json` test for the file
  (and `.agents/hooks.json` emits valid allow/empty JSON on missing or broken hooks).
- **A guard needs `block` and `allow` examples.** They are its tests. A lesson leaves the ledger only through a
  `[[retired]]` entry with a reason.

## Pitfalls

- **Check "last seen" first.** The first run showed the unit-test gate failing in 35 of 143 runs; almost all came
  from two wall-clock tests that had been fixed three days before.
- **Match commands, not text.** Rules run on the parsed command (`shellscan.py`), so commit messages, heredocs and
  comments do not trigger them. A plain regex over the whole command line does.
- **Hooks see Claude Code and Antigravity.** Both wire `.claude/settings.json` and `.agents/hooks.json` to
  `tools/workflow/hook.py`, and `transcripts.py` parses both transcript formats (filtering Antigravity sessions to this
  repo and skipping worker briefs for owner-message detection). `opencode` and Copilot workers are not hooked; briefs
  for them can use `python3 tools/workflow/hook.py pretool --command '<bash>'` as a check.
- **Old reports lie.** The usage report said the Mosquito cockpit fails its gate; a fresh run gave 0 defects. `loop.py start`
  measures first for this reason.
- **Hooks load at session start.** A session that was open before a change keeps the old wiring, but reads the
  current `lessons.toml` of the checkout it started in.
- **Multi-host transcripts and secondary-host gate mismatches.** The primary Fedora host holds Claude Code transcripts,
  while a secondary Debian 13 build host holds Antigravity transcripts; `retro.py finish` preserves distinct `(date, days)`
  entries in `scorecard.json`, and `due_reason()` falls back to the latest scorecard date when local cache has no
  `finished` timestamp. On Debian 13, `python` gate runs fail on 4 pre-existing host-environment tests
  (`test_structures_fixture.py` GEOS/Shapely 2.1.0 digest vs Fedora reference, and `test_youtube_kit.py` missing
  `rsvg-convert`/`cairosvg` despite `gi.repository.Rsvg` being installed); never alter goldens to mask host drift.
- **Inline Python scripts:** use `python3 - <<'PY' ... PY` heredocs instead of `python3 -c '...'` with `\"` inside
  f-string `{...}` (guarded by `inline-python-quote-escape`).

## Key Entry Points

- Jobs: `tools/workflow/jobs.py` (`start`, `adopt`, `wait`, `status`, `stop`), by PID, survives the session.
- State: `tools/workflow/status.py [--remote]`: running, merged, rebuilt. Use it for reports and handovers.
- Closed loop: `tools/workflow/loop.py`, definitions in `tools/workflow/loops/`, skill `closed-loop`.
- Local state: `~/.cache/iron-skies/workflow/` (notes, loop runs) and `~/.cache/iron-skies/jobs/`.
- Hooks: `.claude/settings.json` (Claude Code) and `.agents/hooks.json` (Antigravity) -> `tools/workflow/hook.py`.
- `.claude/skills` is a link to `.opencode/skills` and `.agents/skills.json` points there too: one set of skills for all agents.

## Verification

```bash
python3 tools/workflow/retro.py check
python3 -m unittest tests/python/test_workflow_guard.py tests/python/test_workflow_jobs_and_loop.py
```
