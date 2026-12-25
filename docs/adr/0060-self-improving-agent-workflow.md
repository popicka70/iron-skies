# ADR-0060: Self-improving agent workflow

- **Status:** Accepted
- **Date:** 2026-12-25
- **Area:** tools, docs, workflow
- **Related:** [ADR-0015](0015-open-code-protected-assets.md), [spec 0110](../specs/0110-self-improving-agent-workflow.md),
  [workflow page](../wiki/agent-workflow-loop.md)

## Context

Agents do almost all work here. `AGENTS.md` asked them to write lessons down, but nothing measured whether a written
lesson helped. It often did not. In 11,859 recorded Bash commands there were about 120 wait loops on process names,
although the wiki warned against them; the orchestration guide even recommended them. 349 Godot runs had no isolated
profile. The owner had to ask whether work was running, merged or rebuilt.

The owner wants this to work without reviewing each change (2026-12-25).

## Decision

1. **Lessons are data** (`tools/workflow/lessons.toml`) with a stage (doc, tool, guard, gate) and a rule that finds the
   mistake in past sessions.
2. **Hooks** stop commands that repeat a lesson, ask for a reflection after friction, and ask for a retro when one is due.
3. **A retro** compares the rate of each mistake before and after its fix. A lesson that does not work moves up a stage.
   The agent merges the result itself when the gate is green.
4. **A referee** (`loop.py`) runs closed improvement loops. The agent proposes; the tool builds, measures, keeps or
   reverts. Gates, tests and baselines are outside its reach.
5. **Fixed limits.** The loop may not change permission settings, the owner's decision list, licensing, privacy or
   content rules, or gate thresholds. A lesson leaves the ledger only with a recorded reason.

## Alternatives considered

| Option | Why not |
| --- | --- |
| More text in `AGENTS.md` | Already tried; the measured mistakes were documented ones. |
| Regular expressions over the whole command line | They fire on commit messages and heredocs, and the suggested one missed `pgrep -fa`. |
| Git hooks through `core.hooksPath` | They would reach every agent, but replace the Git LFS hooks of this repository. |
| A timer that starts an unattended agent | Runs with nobody present and costs quota when nothing happened. The Stop hook does it after real work. |
| Retro that only proposes | The owner asked not to review each change. |

## Consequences

- Hooks work in Claude Code only. Other agents get the same rules as text and through the tools.
- A wrong guard rule can stop correct commands. Rules carry examples as tests, and hooks fail open when they break.
- Transcripts stay on the owner's machine; the public repository gets counts only.
- Reflection and retro cost some tokens in sessions that changed the repository.
