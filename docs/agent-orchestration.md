# Agent orchestration

How parallel work is split between one **orchestrator** and several **worker** models, which
worker gets which task, how workers are launched and isolated, and how their output is
evaluated before it reaches `main`. Workers follow [`../AGENTS.md`](../AGENTS.md), the active
spec and the playbooks; this document is for the orchestrator (and for a human starting a
worker by hand).

## Roles

| Role | Who | Does | Does not |
| --- | --- | --- | --- |
| **Owner** | the human | sets priorities, approves outward-facing steps (content uploads, releases, licence decisions), may start workers in their own sessions | — |
| **Orchestrator** | Claude Opus in Claude Code | picks the next work, writes briefs and specs, launches and watches workers, **evaluates** their branches, writes rework briefs, does small fixes, ticks specs, merges with `--no-ff`, watches CI, cleans worktrees | the bulk implementation; trusting a worker's report without re-checking it |
| **Worker** | a model in a CLI (below) | implements one brief in one worktree on one feature branch, commits per step, writes a report | push, merge, switch branches, touch `main`, publish anything |
| **Arbiter** | an expensive model, read-only | decides a stuck question (see [Escalation](#escalation)) | implementation |

## Worker pool

All workers run headless from a CLI in a git worktree. Cost and capability as observed in this
project (2026-12); re-rate when a model surprises in either direction.

| Tier | CLI and model id | Cost | Strengths seen | Weaknesses seen | Use for |
| --- | --- | --- | --- | --- | --- |
| **L — local** | `opencode run -m atomik/ernie-5.5-flash-exl3` (served by the LAN host `atomik:9000`; other local models there: `glm-5.3-flash-exl3`, `qwen3.8-27b`, `minimax-m3.1-flash-exl3`) | free | clean, well-scoped C# changes with tests (spec 0012 flight-model realism: five steps, defaults-off discipline, docs in step) | **no image input** (cannot look at renders, masks or screenshots — it checks them by statistics); the host serves two sessions | engine-free code (`src/IronSkies.FlightModel`), tests, docs, tooling with a crisp spec — **first choice for code** |
| **C — cloud flash** | `opencode run -m ollama-cloud/deepseek-v4.1-flash` (alternatives: `ollama-cloud/glm-5.3-flash`, `ollama-cloud/kimi-k2.7-code`; harder: `ollama-cloud/deepseek-v4-pro`) | low | long autonomous pipelines (structures regions R01–R10, aircraft P-47…B-26B), follows playbooks, runs builds for hours | over-claims in reports; misses visual defects (masks, paint, glazing) until shown; dismissed a good drawing; **session dies on images > ~1,700 px** | world-structures regions, aircraft art/FDM pipelines, packaging tooling — **first choice for long pipelines** |
| **P — Copilot, code** | `copilot -p … --model mai-code-2` (lighter: `mai-code-2-flash`; alternatives `gpt-5.3-codex`, `gpt-6.2-sol`) | Copilot credits | stronger reasoning on code/maths | metered; not yet rated in this repo | a task a tier-L/C worker failed **twice** in review, or one that needs careful reasoning from the start (net protocol, determinism, numerical methods) |
| **A — arbiter** | `copilot -p … --model gpt-6.2-astra` | **expensive** (draws credits fast) | — | — | **decisions only**, read-only, time-boxed, when tiers L/C/P and the orchestrator disagree or are stuck (see Escalation) |

The owner may also run a worker in a separate interactive session (for example spec 0013 in
Copilot). Treat it like any other lane: it gets a branch, a spec and an orchestrator review.

## Routing

1. **Code with a crisp spec** (flight model, AI, net, tests, small tools) → **L**.
2. **Long, tool-heavy pipelines** (structures regions, aircraft roster entries, content packing)
   → **C** (`deepseek-v4.1-flash`).
3. **Needs judgement on images** (masks, overlays, snapshots) → C or P, never L alone (tier L has no
   image input); the orchestrator **always** looks at the images itself during evaluation and, when an
   L worker produces images, writes exact camera framings into the brief and reviews them itself.
4. **Second failed review round** on the same defect → re-run the rework on **P** (`mai-code-2`)
   with the review history attached, or the orchestrator fixes it directly if it is small
   (< ~1 h, a few files: the C-47 paint, the B-26B nose).
5. **A decision nobody can settle** → **A**, once, with a written question.

## Lanes and conflicts

At most **one worker per lane**, and lanes must not share files. Every brief carries a
**"Do not modify"** list naming what other running lanes own. Typical lanes:

| Lane | Owns | Heavy resources |
| --- | --- | --- |
| Structures region (spec 0010) | `theatres/<region>/`, `tools/mapgen/*` rules, `docs/media/structures/`, spec 0010 row | `build_structures.py` (one at a time on the machine, ≤ 24 GiB RSS, hours) |
| Aircraft roster entry (spec 0011) | `art/aircraft/<id>/`, `tools/blender/build_<id>.py`, `game/assets/aircraft/<id>/`, spec 0011 row | Blender (one at a time, `--threads 6`), Godot snapshots (GPU lock) |
| Flight-model systems (0012, S1–S6) | `src/IronSkies.FlightModel/**`, tests | CPU only |
| AI / missions (0013) | `src/IronSkies.FlightModel/Ai/`, mission wiring in `game/scripts/Main.cs` | headless Godot |
| Content tooling (ADR-0013) | `tools/package_terrain.py`, `tools/fetch_*.py`, `tools/publish_content.sh` | disk (~10 GB per dry run), I/O |

Shared files (`game/scripts/AircraftVisual.cs`, `Gallery.cs`, `DamageDecals.cs`,
`export_presets.cfg`, the spec index) are touched by several lanes in small, additive hunks;
the orchestrator resolves those at merge time.

Machine rules (the briefs repeat them): check `free -g` before Blender/Godot/builds; GPU work
through `flock /tmp/iron-skies-gpu.lock` after `pgrep -fa "godot.*europe-1944"`; scratch only in
`~/.cache/iron-skies/<lane>/`; terrain sets are read-only symlinks; no `/tmp` for big files.

## Launching a worker

Worktree (once per lane):

```bash
M=/home/pavel/GitHub/iron-skies; W=/home/pavel/GitHub/iron-skies-wt/<lane>
git -C $M worktree add -q -b feature/<spec>-<topic> $W main
(cd $W/game/assets/terrain && for d in $M/game/assets/terrain/*/; do n=$(basename $d); [ -e "$n" ] || ln -s "$d" "$n"; done)
ln -s $M/reference-photos $W/reference-photos     # aircraft lanes
cp -a $M/game/.godot $W/game/                     # anything that runs Godot
mkdir -p ~/.cache/iron-skies/<lane>
```

Worker command (background, log to the orchestrator's scratch dir):

```bash
# tier L / C (opencode)
cd $W && opencode run -m atomik/ernie-5.5-flash-exl3 --auto --title <lane> -f brief.md \
  "Implement the attached brief exactly. …" > $LOG 2>&1
# tier P (Copilot CLI): credits capped, scratch dir allowed, push/merge/release denied
copilot -C $W -p "$(cat brief.md)" --model mai-code-2 --allow-all-tools \
  --deny-tool='shell(git push)' --deny-tool='shell(git merge)' \
  --deny-tool='shell(git switch)' --deny-tool='shell(git checkout main)' \
  --deny-tool='shell(gh release)' --deny-tool='shell(gh pr)' \
  --add-dir ~/.cache/iron-skies/<lane> --no-ask-user --max-ai-credits <n> \
  --share $SCRATCH/<lane>-session.md --usage-output-file $SCRATCH/<lane>-usage.json > $LOG 2>&1
# tier A (arbiter): no --allow-all-tools, so non-interactive mode denies every write and
# shell request that is not read-only; small credit cap
copilot -C $W -p "$(cat question.md)" --model gpt-6.2-astra --no-ask-user \
  --max-ai-credits <small> --usage-output-file $SCRATCH/arbiter-usage.json > $LOG 2>&1
```

Deny rules win over `--allow-all-tools`, so the Copilot tiers cannot push or merge even if a
brief is misread; opencode workers rely on the brief, and the orchestrator checks
`git log origin/<branch>` and `main` after every run.

If the orchestrator's session restarts, running workers keep going but are no longer tracked:
find them with `pgrep -fa "opencode run|copilot -p"` and re-attach a waiter
(`tail --pid=<pid> -f /dev/null`) so their exit is noticed.

## Writing a brief

A brief is the worker's whole context. Sections, in order:

1. **Where you are**: branch, worktree, read-only symlinks, what to read first (AGENTS.md,
   playbook, spec row, worked examples with `git log` commands).
2. **Review gates the orchestrator will check** — stated as checks the worker can run itself.
3. **Specifics**: the type/region/feature, published data to cite, sources and licences.
4. **Do not modify**: files owned by other running lanes.
5. **Resource rules** (above) and the **image rule**: never open an image larger than 1200 px
   or ~1 MB; downscale or crop first.
6. **Rules**: commit as you go (one topic per commit, numbers in the body, the worker's
   `Co-Authored-By` trailer), no push/merge/branch switch, no uploads, wait for background jobs,
   leave nothing running.
7. **Report**: per step `file:line`, measured numbers, what was looked at, what is unsure.

A **rework brief** lists each defect with the evidence (image, number, file:line), says what to
keep, and is concatenated with the original brief. Work goes on in new commits on top.

## Evaluation

The orchestrator never merges on the report alone. Per branch:

1. `git log main..HEAD`, `git diff --stat main...HEAD`; is the branch on current `main`, does it
   merge cleanly (`git merge-tree --write-tree main HEAD`)?
2. **Re-run the numbers** that gate the work, in the worktree: `dotnet build && dotnet test`,
   `python3 -m unittest discover -s tests/python`, `check_licenses.py`, plus the lane's own gate
   (blueprint score, takeoff tests, structures checker + digest, dry-run byte comparison).
   Compare with `main` where behaviour must not change (golden takeoffs; run the same test
   twice if a result looks flaky — the Ju 88 takeoff is).
3. **Look** at the evidence: masks-on-source and overlays **regenerated from the branch's final
   blueprint on every review round, not only the first** (a dimension or extension line touching
   the outline seals a region into the mask — the B-17G dorsal-fillet wedge and squared fin cap, the
   B-26B fin corners — and the model then matches the leak with a good-looking IoU), snapshots and zoomed crops (both
   sides, top, rear, bottom), review screenshots, generated docs. Downscale first.
4. **Read the diff** of shared code for correctness: determinism, allocations, defaults-off,
   physical plausibility, security (no secrets, safe extraction), absent key = unchanged output.
5. **Verdict**:
   - **accept** → tick the spec row, changelog line, merge `--no-ff`, push, watch CI
     (`gh run list --commit <sha>` → `gh run watch <id> --exit-status`), clean the worktree;
   - **fix** small defects directly (orchestrator commit with numbers in the body);
   - **rework** with a rework brief (same worker, or escalate per Routing);
   - **drop** if unusable — tell the owner first.
   Tell the owner the verdict before changing a branch the owner started.

Failure patterns seen so far, worth checking every time: dimension/extension lines leaking into a
flood-filled mask; typed polygons instead of the
drawing's lines; masks without nacelles or reversed nose-to-tail; a good drawing dismissed for
a worse one; drawings in ground attitude lofted as level; flat boxes stacked on curved
surfaces; noisy traced profiles lofted into washboards; markings outside the painted view or
clipped at the shoulder; soft gear; new behaviour switched on by a non-zero default; reports
that claim a gate passed when it did not run.

## Escalation

- Same defect after **two** rework rounds → tier P, or the orchestrator fixes it.
- Worker crash (context/image/request size) → resume brief: inspect `git status`, commit what
  is sound, continue; never restart from scratch over uncommitted work.
- **Arbiter** (tier A) only for a decision: two credible options and evidence that does not
  settle it (e.g. which drawing is authoritative when two PD sources disagree by metres, or
  whether a physics change is plausible). Write the question with the options, the evidence and
  the decision needed; ask for a short answer with reasons; no edits. Record the answer in the
  spec's "Risks and decisions".
- Licence questions, uploads, releases, destructive or production-affecting steps → the owner.
