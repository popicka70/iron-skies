# Iron Skies

Read @AGENTS.md. It is the canonical agent instruction file for this repository:
goal, source-of-truth order, specification convention, branch/commit workflow, required
checks and licensing rules. Active workstreams are listed in `docs/specs/README.md`;
world structures follow `docs/structures-playbook.md` (specs 0009 and 0010) and
aircraft follow `docs/aircraft-playbook.md` (specs 0006 and 0011).

Claude Code only: `.claude/settings.json` runs the workflow hooks (`tools/workflow/hook.py`). When a
command is stopped with `[workflow-guard:<id>]`, use the way the message gives; do not look for a way
around it. If a rule stops a correct command, narrow it in `tools/workflow/lessons.toml` with an `allow`
example. When the Stop hook asks for a reflection or a retro, do it. `.claude/skills` links to
`.opencode/skills`.
