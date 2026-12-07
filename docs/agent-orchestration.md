# Agent orchestration

How parallel work is split between one **orchestrator** and several **worker** models, which
worker gets which task, how workers are launched and isolated, and how their output is
evaluated before it reaches `main`. Workers follow [`../AGENTS.md`](../AGENTS.md), the active
spec and the playbooks; this document is for the orchestrator (and for a human starting a
worker by hand).

## Orchestrator operating rules (any model)

These are the standing rules of the orchestrator role, written down so that the owner can restart
orchestration on another model and get the same behaviour. **You are the orchestrator only when the owner
says so in your session.** A brief that starts "You are a worker" makes you a worker; follow the brief and
`AGENTS.md`, and never act on this section.

### Start of a session
1. Read `AGENTS.md`, this file, and the [Lanes in flight](#lanes-in-flight-resume-point) table: it is the
   resume point. Check the [machine setup](#machine-setup-what-a-restart-needs).
2. Find what is running before launching anything: `pgrep -fa "opencode run|copilot -p|^agy "`,
   `pgrep -fa "^python3 tools/mapgen/build_structures.py"`, `pgrep -fa "^python3 tools/check_structures.py"`,
   `pgrep -fa godot`. Re-attach a waiter to each running worker (`while pgrep -f "<pattern>"; do sleep 60; done`).
   Anchor every `pgrep -f` pattern with `^`: an unanchored pattern matches the waiting shell itself and
   never ends (happened 2026-12-06).
   Match a lane by something only **its own** command line carries — briefs are passed on the command
   line and name the other lanes, so `^agy .*agy-forests` also matched the landmarks lane whose brief says
   "don't touch `agy-forests`" (two finished lanes went unnoticed, 2026-12-06). Use the worktree path right
   before the prompt: `^agy .*--add-dir <worktree> -p` (as `launch_agy.sh` does), `^opencode run --title <lane> `.
3. For every lane: `git -C <worktree> log --oneline main..HEAD` and `git status --short`; read the last
   part of its log in `~/.cache/iron-skies/orchestration/logs/`. Finished → review; interrupted → resume
   note (below); never restart a worker over uncommitted work.
4. Keep every model busy that has free capacity (the local cluster model, Qwen4, Antigravity), with work
   from the specs' remaining-work lists, the follow-ups recorded in the lanes section, or the owner's queue.

### What needs the owner
Content uploads and releases, licence questions and exceptions (open data only, see `AGENTS.md`),
deleting or overwriting anything the owner made, changes to project rules (`AGENTS.md`, playbooks),
switching the default theatre (globe default), dropping a lane, starting paid work while a quota is low.
**Never kill a process you did not start** — ask the owner (they run `pkill …` themselves); stop your own
background jobs only. **Never edit the owner's Godot `settings.cfg`**; every Godot run uses an isolated
`XDG_DATA_HOME`. Before an outward-facing or hard-to-reverse step, say what you will do and wait.

### Privacy and secrets
Never put the owner's e-mail address, name, account ids or anything from `git config`/commit metadata into
requests to external services (User-Agent headers, URLs, payloads, web searches) — use a generic client
name (`IronSkies-reference-fetch/1.0 (open-source flight sim; contact via repo)`). Workers get the same
rule in every brief (a Qwen4 lane leaked the owner's address to Wikimedia on 2026-12-06). No secrets in
the repo, briefs or logs you commit.

### Quotas and model choice (state 2026-12-06 — update this list when it changes)
- **Copilot credits** are nearly used up for December 2026: no Copilot (tier P/P+/A) lanes until January
  2027; the orchestrator does feature/code work itself or routes it to Antigravity.
- **Ollama cloud** (tier C) hits its weekly limit after about a day of two lanes; the same DeepSeek V4.1
  Flash runs locally on the cluster (`atomik/deepseek-v4.1-flash-exl3-sudosing`) without a limit.
- **Local cluster** (`http://atomik:9000`) serves **one model at a time**; switching is explicit
  (`POST /status/select`) and a cold load takes ~15 min. Check `/status` before launching a lane on it.
- **Qwen4** runs in Unsloth Studio on another machine (`http://192.168.20.12:8888/v1`, provider
  `unsloth-studio`); it can stop if the owner restarts it — check `/v1/models` (`"loaded": true`), and on
  "No model is loaded" ask the owner to reload it, then resume the lane.
  **Use Qwen4 only with a reason** (owner, 2026-12-06): it is a small model and heats the owner's room. Prefer Gemini
  (tier G) or the local DeepSeek for new lanes, especially anything judged visually (landmarks: Qwen4 kept a pink brick and missed
  bright apron slabs in Belarus round 2); keep Qwen4 for small text/code chores or when the other pools are busy.
- **Antigravity** (tier G): `agy usage` shows the separate Gemini and Claude/GPT quotas. Gemini 4 Neon (High) has image input and
  plenty of quota (round 1 of a 2.6 h lane used ~2 % of the five-hour limit): first choice for visual and feature lanes.

### Machine limits (repeat them in every brief)
- At most **two `build_structures.py`** at once (count distinct `--theatre` values, not processes — each
  build has worker children), `--workers 2`, ≤ 16–24 GiB RSS cap.
- At most **one `check_structures.py --registry`** at once (12–21 GB each; 20.8 GB at 40 regions, 2026-12-06).
- **pop9** (second build host, Ryzen 9700X, 60 GB; `ssh pavel@pop9`, repo `~/github/iron-skies`, venv `~/.venvs/iron-skies`,
  inputs mirrored from this machine: `~/.cache/iron-skies/{osm,poly,ghsl}`, `game/assets/terrain/*/structures` with `--delete`).
  Its own limit: two `build_structures.py` there. Builds are driven from here by
  `~/.cache/iron-skies/orchestration/l2-rebuild/pop9_driver.sh` (claims regions, builds remotely, copies back, installs and
  checks here); install and registry checks always run on this machine. pop9 also serves Qwen4 from its GPU: cap builds at 16 GiB.
  pop9 builds are ~1.8× faster (pas-de-calais 2,129 s vs 3,819 s) and not byte-identical to this machine's: the same cells,
  footprints, archetypes and object ids, but floating-point fit choices differ for ~1 in 300,000 buildings (Python 3.13 vs 3.15;
  not numpy AVX-512 — disabling it changed nothing). The checker and registry checks are unaffected; digests are per machine.
  **Parallel builds on pop9 (2026-12-07):** pop9 has GitHub access now (`git fetch origin` works) and three checkouts — `~/github/iron-skies`
  plus build worktrees `~/github/iron-skies-b` and `~/github/iron-skies-c` whose `game/assets/terrain/*` entries are symlinks into the main
  clone (tracked dirs keep their files; untracked data sets and region dirs are linked), so every build reads the shared terrain data and
  writes `~/github/iron-skies/game/assets/terrain/<region>/structures`, the path the copy-back reads. Run up to three builds at once on
  **different regions**, one per checkout (16 threads, ~37 GB free with one build; each build ≤ 16 GiB). Lane branches are not on GitHub:
  push them over SSH (`GIT_LFS_SKIP_PUSH=1 git push pavel@pop9:github/iron-skies HEAD:refs/heads/orch-<lane>`) and check out with
  `GIT_LFS_SKIP_SMUDGE=1` in the checkout you use. To see what runs: `ps -eo args | grep '^/.*python.*build_structures'` (plain `pgrep -f`
  inside an ssh command matches itself).
- GPU work through `flock /tmp/iron-skies-gpu.lock`, one windowed Godot run at a time; Blender one at a
  time; check `free -g` first.
- **Never invoke `godot` bare**: through `tools/run_gates.sh`, or with `XDG_DATA_HOME=~/.cache/iron-skies/<lane>/xdg`.
- Durable files live under `~/.cache/iron-skies/` (briefs, logs, backups, scripts); `/tmp` and the
  session scratchpad are lost on reboot — long-running scripts must be resumable from there (example:
  `~/.cache/iron-skies/orchestration/l2-rebuild/` with its `done.txt`).

### Briefs
Follow [Writing a brief](#writing-a-brief). Before writing type or region specifics, grep `AGENTS.md` and
the playbook for rules that apply and keep the brief consistent with them — workers treat the brief as
authoritative and will rewrite a rule the brief contradicts (the He 111 tail-swastika incident); a rule that
looks wrong goes to the owner. Image limits per model: DeepSeek never opens images > 1200 px (the session
dies), Qwen4 > 768 px. Every brief carries the "Do not modify" list of other running lanes, the machine
limits, the privacy rule and the report format. Save it to `~/.cache/iron-skies/orchestration/briefs/<lane>.md`
before launching, and add the lane to the lanes table in the same push.

### Review and merge
Follow [Evaluation](#evaluation): re-run the gates yourself, look at every image the worker produced
(downscaled), read the shared-code diff, and never merge on the report alone. Landmark lanes get a
real-scale render review **every round**; typical failures are one flat roof over a complex plan, a big
grey podium or plaza slab, wrong materials (white render on a red-brick building), house-scale churches.
`git diff main...HEAD -- AGENTS.md docs/*playbook*.md` must show no rule edits you did not ask for.

**Structures region merge routine** (spec 0010):
1. In the lane worktree: `git merge main`; resolve the usual conflicts by keeping both sides — the
   `regions` list in `theatres/structures-regions.toml` is the union (main's order first, the lane's new
   regions appended), spec 0010 table rows and changelog lines both stay, test classes both stay,
   `precincts.tres` both sides sorted. Check `git diff --name-only --diff-filter=U` is empty before any test.
2. `tools/run_gates.sh --only build,unittest,python,licenses`.
3. If main's structure code changed since the lane built (for example the L2 palette, `898891b`), rebuild
   the lane's bundles with `--force` in its worktree first.
4. Install the lane's packs into the main checkout (`rm -rf` the target, `cp -a --reflink=auto`); back up
   anything replaced to `~/.cache/iron-skies/backup/<timestamp>/`.
5. One registry cross-check (`check_structures.py <manifest> --registry theatres/structures-regions.toml`):
   0 duplicate object ids, else rebuild the later side with the earlier owner installed.
6. Merge `--no-ff` from the `iron-skies-wt/merge-main` worktree (main stays checked out there while the
   main checkout may be detached for rebuilds), update the lanes table and the merged-lanes paragraph,
   push, watch CI.

### After every push
**CI is manual-only since 2026-12-06** (owner: GitHub Actions minutes nearly used up this month; `ci.yml` has only
`workflow_dispatch`). Pushes start no run: the local `tools/run_gates.sh --only build,unittest,python,licenses` on the merged
tree is the merge gate. Trigger CI by hand only when the owner asks or before a release: `gh workflow run ci.yml --ref main`,
then watch it. When the push trigger is back: `gh run list --branch main` → the run whose head SHA is your commit →
`gh run watch <id> --exit-status`.
A red CI blocks the next merge; tests that need local-only content (ADR-0013 packs, LFS models) must skip
when it is absent (CI stayed red for 15 h on 2026-12-04/05 while local gates passed).

### Reporting to the owner
Lead with the outcome and the decision needed, then the evidence (numbers, images looked at). Say plainly
when something failed, was skipped or is still running; never claim a gate passed that did not run. When
a worker's work is not accepted, give the verdict and the concrete defects.

### Persisting knowledge
Method and progress belong in the repo, not in a chat: specs keep their status table and changelog
current, playbooks gain every new pitfall, this file keeps the worker tiers, quotas and lanes current.
Anything you learn about the owner's preferences that changes how the role works goes into this section.

## Roles

| Role | Who | Does | Does not |
| --- | --- | --- | --- |
| **Owner** | the human | sets priorities, approves outward-facing steps (content uploads, releases, licence decisions), may start workers in their own sessions | — |
| **Orchestrator** | one session the owner names (Claude Opus in Claude Code by default; the owner may restart it on another model — Gemini in Antigravity, a model in opencode — and the rules below stay the same) | picks the next work, writes briefs and specs, launches and watches workers, **evaluates** their branches, writes rework briefs, does small fixes, ticks specs, merges with `--no-ff`, watches CI, cleans worktrees | the bulk implementation; trusting a worker's report without re-checking it |
| **Worker** | a model in a CLI (below) | implements one brief in one worktree on one feature branch, commits per step, writes a report | push, merge, switch branches, touch `main`, publish anything |
| **Arbiter** | an expensive model, read-only | decides a stuck question (see [Escalation](#escalation)) | implementation |

## Worker pool

All workers run headless from a CLI in a git worktree. Cost and capability as observed in this
project (2026-12); re-rate when a model surprises in either direction.

| Tier | CLI and model id | Cost | Strengths seen | Weaknesses seen | Use for |
| --- | --- | --- | --- | --- | --- |
| **L — local** | `opencode run -m atomik/ernie-5.5-flash-exl3` **or `atomik/deepseek-v4.1-flash-exl3-sudosing` (same DeepSeek V4.1 Flash as tier C, 2.8 bpw, vision, 262k — no Ollama limit; the cluster is single-tenant: switch explicitly with `curl -X POST http://atomik:9000/status/select -d '{"model":"<id>"}'`, cold load ~15 min)** (served by the LAN host `atomik:9000`; other local models there: `glm-5.3-flash-exl3`, `qwen3.8-27b`, `minimax-m3.1-flash-exl3`) | free | clean, well-scoped C# changes with tests (spec 0012 flight-model realism: five steps, defaults-off discipline, docs in step) | **no image input** (cannot look at renders, masks or screenshots — it checks them by statistics); the host serves two sessions | engine-free code (`src/IronSkies.FlightModel`), tests, docs, tooling with a crisp spec — **first choice for code** |
| **L2 — local small** | `opencode run -m unsloth-studio/unsloth/Qwen4-35B-A3B-GGUF` (another machine, runs in parallel with the cluster; text only, 217k ctx) | free | three clean lanes 2026-12-04/05: CLI precedence fix with tests, docs refresh + cockpit GLB slimming with hash proofs, honest source research (quote verified) | small model, no image input | small, crisp code/doc fixes with a log-verifiable test |
| **C — cloud flash** (weekly usage limit on the Ollama account — hit 2026-12-04; plan for it) | `opencode run -m ollama-cloud/deepseek-v4.1-flash` (alternatives: `ollama-cloud/glm-5.3-flash`, `ollama-cloud/kimi-k2.7-code`; harder: `ollama-cloud/deepseek-v4-pro`) | low | long autonomous pipelines (structures regions R01–R10, aircraft P-47…B-26B), follows playbooks, runs builds for hours | over-claims in reports; misses visual defects (masks, paint, glazing) until shown; dismissed a good drawing; **session dies on images > ~1,700 px** | world-structures regions, aircraft art/FDM pipelines, packaging tooling — **first choice for long pipelines** |
| **P — Copilot, code** | `copilot -p … --model mai-code-2` (lighter: `mai-code-2-flash`; alternatives `gpt-5.3-codex`, `gpt-6.2-sol`) | Copilot credits | well-specified code and data at ~¼ of Sol's cost (takeoff determinism, formation gates, B-17G CoG fix) | failed a hard physics bug twice with threshold hacks; landmark art is massing-level (London: LOD0 4.5k–23k tris, far review shots) | a task a tier-L/C worker failed **twice** in review, or one that needs careful reasoning from the start (net protocol, determinism, numerical methods) |
| **P+ — Copilot, Sol** | `copilot -p … --model gpt-6.2-sol` | ~3–4× MAI Code 2 per task | **showpiece art and hard reasoning**: Paris authored landmarks (7, LOD0 38k–107k, accepted first pass twice), the gear-physics root cause in 21 min after two failed MAI rounds | cost (Paris 963 credits, gear 398); ran a structures build next to another (enforce the one-build rule in the brief) |
| **A — arbiter** | `copilot -p … --model gpt-6.2-astra` | **expensive** (Spitfire IX exterior probe: 961 credits / 29 min round 1, 1,417 total after one rework) | precise geometry and fit (cockpit pane fit 80 → 4.7 mm, IoU up, honest measured report, fast); took a rework list cleanly | round 1 traded surface detail for clean geometry (panel lines lost, camo soft) — texture work no better than Sol | **decisions only**, read-only, time-boxed, when tiers L/C/P and the orchestrator disagree or are stuck (see Escalation) |
| **G — Antigravity** (added 2026-12-06, trial) | `~/.cache/iron-skies/orchestration/launch_agy.sh <lane> <model>` → `agy --model <id> --dangerously-skip-permissions --output-format stream-json --add-dir <worktree> -p "<brief>"` (`-p` takes the prompt as its value; models: `agy models` — Gemini 4 Neon/Carbon/Hydrogen at low…xhigh, plus Claude Opus/Sonnet 5.5; quota: `agy usage`, separate weekly and 5-hour limits for Gemini and for Claude/GPT) | Antigravity plan quota (not Copilot credits) | first lane running (forests east) | not rated yet | code/data lanes while Copilot credits are low; keep its Claude models for review-style work |

The owner may also run a worker in a separate interactive session (for example spec 0013 in
Copilot). Treat it like any other lane: it gets a branch, a spec and an orchestrator review.

## Routing

1. **Code with a crisp spec** (flight model, AI, net, tests, small tools) → **L**.
2. **Long, tool-heavy pipelines** (structures regions, aircraft roster entries, content packing)
   → **C** (`deepseek-v4.1-flash`).
3. **Needs judgement on images** (masks, overlays, snapshots) → C or P, never L alone (tier L has no
   image input); the orchestrator **always** looks at the images itself during evaluation and, when an
   L worker produces images, writes exact camera framings into the brief and reviews them itself.
4. **Detailed art (landmarks, showpiece models) and hard physics/reasoning** → **P+ Sol** directly.
5. **Second failed review round** on the same defect → re-run the rework on **P** (`mai-code-2`), or **P+ Sol** if P already failed it,
   with the review history attached, or the orchestrator fixes it directly if it is small
   (< ~1 h, a few files: the C-47 paint, the B-26B nose).
6. **A decision nobody can settle** → **A**, once, with a written question.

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

Worktree (once per lane — the script does the terrain symlinks, the tracked regions'
git-ignored content, `game/.godot`, `reference-photos` and the scratch dir; see
[§Machine setup](#machine-setup-what-a-restart-needs)):

```bash
tools/new_worktree.sh <lane> feature/<spec>-<topic>
# structures lanes rebuilding an existing region: add --local-region <region-id>
# lanes that never look at reference photos: add --no-photos
```

Worker command (background, log to the orchestrator's scratch dir):

```bash
# tier L / C (opencode)
cd $W && opencode run -m atomik/ernie-5.5-flash-exl3 --auto --title <lane> -f brief.md \
  "Implement the attached brief exactly. …" > $LOG 2>&1
# tier L2 (Qwen4 on Unsloth Studio, opencode)
cd $W && opencode run --title <lane> -m "unsloth-studio/unsloth/Qwen4-35B-A3B-GGUF#high" "$(cat brief.md)" > $LOG 2>&1
# tier G (Antigravity): always through the launcher (validates lane/worktree/brief, refuses main)
~/.cache/iron-skies/orchestration/launch_agy.sh <lane> <model>   # e.g. gemini-4-neon-high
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
find them with `pgrep -fa "opencode run|copilot -p|^agy "` and re-attach a waiter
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
   merge cleanly (`git merge-tree --write-tree main HEAD`)? After `git merge main` into the branch, **check for conflicts before
   running any test** (`git diff --name-only --diff-filter=U`) — a conflicted `Main.cs` fails the build and the gate then runs the old
   binary (happened twice on 2026-12-04).
2. **Re-run the numbers** that gate the work, in the worktree: `dotnet build && dotnet test`,
   `python3 -m unittest discover -s tests/python`, `check_licenses.py`, plus the lane's own gate
   (blueprint score, takeoff tests, structures checker + digest, dry-run byte comparison).
   **Any merge that touches aircraft data, the flight model or `Main.cs` runs the whole game gate set on the merged
   tree** — `--takeoff-test`, `--mission-test`, `--formation-test`, `--strike-test`, `--gunner-test` (once merged),
   `net_smoke_test.sh` — not only the lane's own gate (the spec 0012 data pass silently broke the strike test to 1/3
   because only take-offs were re-run).
   Merges touching aircraft data or the flight model run `tools/check_takeoffs.py` (the all-aircraft take-off goldens).
   Compare with `main` where behaviour must not change (golden takeoffs; run the same test
   twice if a result looks flaky — the Ju 88 takeoff is).

   The whole gate set is one command: **`tools/run_gates.sh`**. It automates item 1's conflict
   guard (refuses to start — exit 2 — on unmerged paths or `^<<<<<<< `/`^>>>>>>> ` markers in
   tracked text files), then `dotnet build` + `godot --headless --import` (+ restoring the
   terrain `.import` files), then the checks above in parallel — `dotnet test`, the python
   tests, `check_licenses.py`, `check_takeoffs.py`, `--mission-test`/`--formation-test`/
   `--strike-test`/`--gunner-test`, `net_smoke_test.sh` on an auto-picked free port — each
   under a `timeout`, at most `--jobs` Godot processes at once (default 4), never taking
   `/tmp/iron-skies-gpu.lock`. Every log lands under `build/gates/<timestamp>/` and a summary
   table (check, result, key number, seconds) ends the run; exit is non-zero on any failure.
   Options: `--quick` (build + dotnet test + python tests + takeoffs), `--only`/`--skip
   <names>`, `--jobs N`. All Godot invocations use an isolated user-data dir
   (`XDG_DATA_HOME=build/gates/xdg`), so the goldens never depend on — and never touch —
   the evaluator's `settings.cfg` (the `default` take-off row resolves with no saved
   settings: built-in spitfire-mk9 + theatre resolution).
3. **Look** at the evidence: masks-on-source and overlays **regenerated from the branch's final
   blueprint on every review round, not only the first** (a dimension or extension line touching
   the outline seals a region into the mask — the B-17G dorsal-fillet wedge and squared fin cap, the
   B-26B fin corners — and the model then matches the leak with a good-looking IoU), snapshots and zoomed crops (both
   sides, top, rear, bottom), review screenshots, generated docs. Downscale first.
4. **Read the diff** of shared code for correctness: determinism, allocations, defaults-off,
   physical plausibility, security (no secrets, safe extraction), absent key = unchanged output.
5. **Verdict**:
   - **accept** → tick the spec row, changelog line, merge `--no-ff`, push, **then in the main checkout `dotnet build game` and
     `godot --headless --import`** (headless runs and the owner's local game use the compiled assembly in `game/.godot/mono` — on
     2026-12-04 it went stale for a day of merges and `--aircraft ar234-b2` silently fell back to another type), watch CI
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

## Machine setup (what a restart needs)

Nothing below is secret; credentials live in each tool's own config and are never copied into the
repo.

| Piece | Where / how | Check after a reboot |
| --- | --- | --- |
| Main checkout | `/home/pavel/GitHub/iron-skies` (branch `main`) | `git status` clean |
| Worker worktrees | `/home/pavel/GitHub/iron-skies-wt/<lane>` (one per lane, see below) | `git worktree list` |
| Generated content | `game/assets/terrain/<region>/…` in the main checkout (not in git; ADR-0013) | `python3 tools/check_structures.py --digest game/assets/terrain/<region>/structures/manifest.json` |
| Durable orchestration files | `~/.cache/iron-skies/orchestration/briefs/` (every brief) and `…/logs/` (worker logs, Copilot usage/session exports). The orchestrator's live scratchpad under `/tmp` is lost on reboot — briefs are copied here | `ls ~/.cache/iron-skies/orchestration/briefs` |
| Worker scratch | `~/.cache/iron-skies/<lane>/`; structures tile cache `~/.cache/iron-skies/tiles/<region>`; backups of replaced bundles `~/.cache/iron-skies/backup/` | — |
| opencode (tiers L/C) | `/usr/local/bin/opencode`; providers in `~/.config/opencode/opencode.jsonc`: `atomik` (LAN host `http://atomik:9000/v1`, local models) and `ollama-cloud` | `opencode models \| grep -E "atomik/ernie-5.5\|ollama-cloud/deepseek-v4.1-flash"`; `curl -s http://atomik:9000/v1/models` |
| Copilot CLI (tiers P/A) | `/usr/local/bin/copilot`, logged in (`copilot login`); sessions in `~/.copilot/session-state/<id>/` (resumable with `--resume=<id>`) | `copilot --version` |
| GitHub | `gh auth status` (push, CI watch, releases) | `gh auth status` |
| GPU lock | `flock /tmp/iron-skies-gpu.lock <cmd>` (file is recreated on demand) | — |
| Godot / Blender / .NET | `godot` 4.7.2 .NET, `blender` 4.5, `dotnet` 10 on `PATH` | `godot --version; blender --version \| head -1; dotnet --version` |

New worktree for a lane — `tools/new_worktree.sh`, run from any checkout of this repo
(terrain sets are symlinks into the main checkout; a lane that rebuilds an existing region's
structures passes `--local-region` to get a **local copy** of that one region's `structures/`
instead of the symlink):

```bash
tools/new_worktree.sh <lane> <branch> [--local-region <region-id>]... [--no-photos]
```

It creates `<wt-root>/<lane>` on `<branch>` from `main` (main checkout and worktree root are
derived from the repo; override with `IRON_SKIES_MAIN` / `IRON_SKIES_WT_ROOT`), symlinks every
`game/assets/terrain/*` set, links the git-ignored `forests/structures/water/osm` content of the
tracked region dirs (europe-1944, normandy-1944 — a fresh worktree has the tracked files but not
those directories), copies `game/.godot`, links `reference-photos` (skip with `--no-photos`) and
creates `~/.cache/iron-skies/<lane>/`. Idempotent: re-running completes what is missing, keeps
what exists, relinks dangling symlinks, never overwrites a local `structures/` copy, and never
switches branches (an existing worktree on another branch is an error, exit 1).

## Resume after a restart

1. Check the setup table above. `pgrep -fa "opencode run|copilot |^agy "` must be empty after a reboot.
2. For each lane below: `git -C <worktree> log --oneline main..HEAD` and `git -C <worktree> status
   --short`. Uncommitted changes of an interrupted worker are **kept** — the resume brief tells the
   worker to inspect them, commit what is sound and continue (never restart over uncommitted work).
3. Relaunch an interrupted lane with its brief from `~/.cache/iron-skies/orchestration/briefs/` plus a
   short resume note ("your previous session was interrupted by a reboot; inspect `git status`/`git log
   main..HEAD`, commit what is sound, continue the brief"). Copilot lanes can instead be resumed in their
   own session: `copilot --resume=<id> -C <worktree> -p "<resume note>" --model <model> …` with the
   same deny rules and credit cap as in [Launching a worker](#launching-a-worker).
4. Finished lanes: review per [Evaluation](#evaluation), merge, then remove the worktree.

## Lanes in flight (resume point)

Merged today after review: A-20G (`eb02075`, columns 1–4/6/8; 5 waits for a published take-off run — 1,177 m on
current main), S5b stores in the game (`7946adb`), spec 0014 water tooling + runtime (`51092ee`; four review packs
installed locally in the main checkout), joypad-name UTF-8 fix (`07d0d71`). Logs `~/.cache/iron-skies/orchestration/logs/<lane>*.log`.
Policy: **one Sol lane at a time**; ERNIE ≤ 2 sessions on atomik.

| Lane | Worktree / branch | Model | Brief | Round in flight |
| --- | --- | --- | --- | --- |
| Belarus landmarks | `iron-skies-wt/qwen-belarus` / `feature/0010-landmarks-belarus` | **L2 Qwen4#high** | `qwen-belarus-r3.md` | round 2 reviewed: Fara accepted, Mir accepted pending a browner brick; **round 3 running**: Nesvizh/Brest pale apron slabs, Brest ring buried by terrain (multi-point placement opt-in), Mir colour; main merged into the branch (`78b188f`, gates 4/4); after it: rebuild belarus + poland-east with landmarks, registry check, merge |
| R34 SE France | `iron-skies-wt/r34` / `feature/0010-r34-france-southeast` | **local DeepSeek V4.1 Flash** | `r34.md` | `france-southeast-1944`, europe/france clip [3.0, 42.3, 7.2, 48.0] minus PACA/Alsace/Swiss owners: Lyon, Vichy, Le Creusot, Clermont, Grenoble, Dijon, Montpellier; era `rhodanien`; parallel with R33 (disjoint at 3.0 E) |
| L2 palette rebuild | main checkout (detached at `898891b`) | orchestrator script | `~/.cache/iron-skies/orchestration/l2-rebuild/rebuild_all.sh` | every installed bundle rebuilt `--force` for the merged-block palette (LOD merge `898891b`); resumable via `done.txt`, per-region backups in `~/.cache/iron-skies/backup/20261206-122246-l2-palette`; progress in `progress.txt` |

Polish noted on review: the S5b smoke column reads as discrete puffs (effects pass later).

Queued after these: the original queue is done (London/Paris optional landmarks remain, low priority). Remaining wave-2 roster
not started: W2-03 Mosquito FB VI, W2-04 P-38J, W2-07 Me 262 A-1a (tier A — cockpits wait for the owner's cockpit decision), W2-13 Ar 234
B-2 (tier B). Open follow-ups: Spitfire XIV prop clearance 0.06 m; B-24J column 5 sources; A-20G/He 111/B-26B/Tempest take-off sources;
S5b smoke puffs; forest canopy soft at 3,000 m; regions outside the 20 structures regions (Iberia, Italy, Scandinavia, Balkans,
eastern Poland) for water/structures. Owner added Ollama and Copilot credits (2026-12-04): DeepSeek back in use. Spitfire IX Astra probe merged `3421ae2` (2 rounds). MP streaming-budget regression fixed + visual warm-up merged (ERNIE, 2 rounds; net smoke now asserts OSM streaming). R30 southern/eastern Ukraine, Crimea + Moldova merged `2a05701` (local DeepSeek; ukraine-south-1944 12,683 cells, ukraine-east-1944 21,658, moldova-1944 5,912, water pack `water-ukraine-south-east-1944`; Kakhovka cascade and post-war HPP decks dropped, Kerch bridge dropped; 0 dup over 40 installed regions; globe only; follow-ups: forests + canopy mask and detail ortho stop at the old ±2,000 km square, so R30 land has no trees and a blocky mosaic ground (biggest visual gap east of 27°E); landmarks — Odessa Opera/Potemkin Stairs, Vorontsov, Livadia, Swallow's Nest, Derzhprom, Bender, Chersonesus; Odessa breakwaters; 1944 lower-Dnieper bed; Kerch pontoon). README redo merged (Antigravity Gemini, ~33 min): 204-line README for the current game, 9 fresh captures in `docs/media/readme/` with regeneration commands, Spitfire the only exterior aircraft shown, licence section per ADR-0015; 41 images no longer linked anywhere (25 `docs/media/m0-*`, 16 `docs/media/aircraft/*`, list in the lane report) — kept, deletion is the owner's call. South-west France landmarks merged (Ollama DeepSeek, 2 rounds): Bordeaux U-boat base (authored dark concrete shell, 11 pen mouths, Fangrost step; `model` now allowed on `kind = "pen"`, absent = recipe bytes unchanged), Saint-André + Tour Pey-Berland, Saint-Sernin, Capitole (pilaster bays), Carcassonne Cité (round 1 had 36 of 45 towers 12–115 m off the walls from a stale frame — regenerated from OSM; 45 slate cones, two rings, fit .990), Albi, Oradour church ruin + 17 OSM `historic=ruins` village shells (fit .12 by design: church ring vs church+village); `france-southwest-1944` rebuilt clean (31,030 cells, digest `cc982ab0…`, installed, backup `~/.cache/iron-skies/backup/france-southwest-structures.20261207-082133`); follow-ups: Carcassonne hill absent in the 30 m DEM, U-boat mouths are flat dark backs, Capitole lacks roofline statues/belfry, Oradour shells read as dark lines at 150 m; registry re-check with R34. Showcase environment merged (Antigravity Gemini, ~79 min, engine-wide): shaded 1944 runway/apron surface types (PSP for Normandy ALGs, concrete bomber class A, Luftwaffe tarmac/grass; `--airfield-profile`/`--airfield-surface`; only one world airfield node exists — multi-airfield placement is future work) with terrain edge blend; elevation-coupled low-sun sky/light/reflections (midday invariant); per-wheel contact shadow decals for all aircraft; frame time −0.06 ms ground / +0.07 ms dawn cockpit; showcase frames refreshed; follow-ups: PSP reads as a uniform waffle far off, sea-horizon grey skirt at low sun, backlit cloud billboards too dark at dawn, airfield buildings are primitives. Game icon merged (Antigravity Gemini, ~18 min): `tools/textures/gen_icon.py` (protected) → `game/assets/ui/icon/` SVG + 16–512 px PNG + ICO, variant C "Gunsight Emblem" chosen from a 3-variant sheet (`docs/media/icon/`); `config/icon`, Windows native icon and export presets wired (`modify_resources` works without Wine); the owner's `~/.local/share/applications/iron-skies.desktop` `Icon=` now points at the SVG (backup in `~/.cache/iron-skies/backup/`). Forests round 3 merged (Antigravity Gemini, ~3.5 h): OSM `wetland=swamp` as a half-density alder/birch/willow forest class (SWP1 tile extension, absent = off; treeless bog/marsh/fen excluded; 68,753 swamp polygons), bundle `forests-swamps` 20,722 tiles digest `00b730a0…` installed (backup `~/.cache/iron-skies/backup/20261207-031620-forests-swamps`); near trees now volumetric low-poly crowns + trunks (~47–70 tris) with spherical crown normals (fixes the X-card look and an atlas cross-bleed bug that drew oak with conifer needles); near/mid matched scale/density/species with Bayer dither handovers at 380–520 m and 1.8–2 km (ΔE 3.08 / 5.49), +0.39 ms frame p50 in dense Ardennes; follow-ups: Finland bog/swamp map-sheet edge (OSM tags), alpha-to-coverage inactive at the default MSAA 0, top-down forest reads sparse (ground between crowns). Spitfire round 3 merged: seated 1944 RAF pilot (exterior only), aircraft-local canopy reflections, `--no-hud` now hides the take-off prompt for every aircraft, Spitfire-only exhaust shimmer/dusk flame/start-up smoke, six README frames in `docs/media/showcase/` with regeneration commands; the remaining gaps are environment (grey runway slab, cool low-sun sky, no tyre contact shadow) → `agy-spitfire` worktree now runs `feature/showcase-environment` (engine-wide). L2 palette rebuild of all installed bundles finished 2026-12-07 01:56 (local `rebuild_all.sh` + two pop9 drivers; pop9 ~1.8× faster, not byte-identical — ~1 in 300k buildings fit differently): 44 regions, each 0 issues, registry cross-check 44 regions / 4,917 shared cells / 2,041 shared blocks / 0 duplicate ids; backups `~/.cache/iron-skies/backup/20261206-122246-l2-palette`. Romanian landmarks merged (Ollama DeepSeek, 2 rounds): Astra Română and Concordia Vega refineries (round 2: 71/67 dark oil-stained tanks in bunded farms, soot works ground, pipe racks — read as dark compounds from the 2.5 km bombing view; operational with 5 burnt shells each, no sourced damage map), Romanian Athenaeum, Arcul de Triumf (plain), Royal Palace with the April 1944 damage, Peleș; round 1 had re-sorted the shared `precincts.tres` (rule: append only, never sort); key finding: authored landmarks are seated on the game's `europe-geodetic-1944/h1200` field, not `h75` — bake that grid for sprawling ground-hugging sites; `balkans-romania-1944` built by the worker (6 landmarks, digest `49f807c1…`, installed, backup `~/.cache/iron-skies/backup/balkans-romania-1944-structures.20261207-191345`); landmark starts regenerated (344). Baltic landmarks merged (Antigravity Gemini, ~2 h, one round): 13 models — Tallinn Toompea/Tall Hermann, town wall, St Olaf's; Riga St Peter's (post-1941 spireless), Cathedral, Castle; Vilnius Gediminas Tower, Cathedral + belfry; Trakai Island Castle as the 1944 ruin (palace + forecourt); Narva Hermann Castle; Kaunas Castle ruin; `baltics-1944` rebuilt on pop9 (13 landmarks, 44,399 cells, installed, backup `~/.cache/iron-skies/backup/baltics-1944-structures.20261207-184817`); landmark starts regenerated (338). Mountain LOD step 1 merged (owner 2026-12-07; Antigravity Gemini, ~102 min): `tools/check_terrain_lod.py` + `TerrainLodCapture` (scripted approaches to Matterhorn, Aneto, Tatras, Ben Nevis, flat + globe); causes: moving polar far grid resampling heights every shift, decimation dropping crests (Matterhorn −744 m at 55 km), abrupt level switches, per-level normals; fix: world-aligned nested CDLOD clipmap rings (400 m–6.4 km, ~95 % sample reuse), crest-preserving far sources, GPU vertex + normal geomorphing in disjoint morph bands, consistent fine normals; pops 81 → 26 of 128 transitions (far 30–45 km 31/32 → 0/32, real 2 s flight steps 0/6), peak error at 55 km 4–14× smaller; frame time Matterhorn −0.02 ms p50, Normandy +0.14 ms p50 / +0.29 ms p95 (at the budget edge — watch); physics height source untouched, take-offs byte-identical; still: continuous morph on steep near cliffs, coarse normals at 40–55 km, coarse globe pages beyond 77 km; a large bright slab shows in the 50 km Matterhorn frame (before and after — investigate). Next: step 2 rocky surface. Landmark model fixes merged (Antigravity Gemini, ~46 min, model-only): stone calibration (Duomo, Arena, Odessa Opera, Garde, Palais des Papes), Uspenski brick browner, Arles theatre columns/stage read, Admiralty ridged roofs + porticoes, St Isaac's granite porticoes, Capitole roofline statues; Vorontsov Shuvalov wing skipped (outside the footprint — needs a precinct/footprint change). Mediterranean landmarks merged (Antigravity Gemini, ~75 min, one round): Valletta (Fort St Elmo, Grand Harbour bastions, Royal Opera House as the April 1942 ruin, St John's Co-Cathedral), Mdina + St Paul's, Palermo and Monreale cathedrals, Cagliari Bastione di Saint Remy; `med-islands-1944` rebuilt on pop9 (9 landmarks, 15,192 cells, installed, backup `~/.cache/iron-skies/backup/med-islands-1944-structures.20261207-170527`); landmark starts regenerated (325); terrain limits: Mdina's cliff smoothed by the 30 m DEM, Valletta shoreline stair-stepped. Destructible buildings Phase 2 merged (spec 0022 D2.1+D2.2, Antigravity Gemini, ~34 min; owner go 2026-12-07): `ObstacleBox` carries canonical id/eave/archetype + flags (`DeferredBridgeOrDam`, `UpperPart`), per-cell `MaxTopZ`, OBB/radius queries, optional `IBuildingDamageReader` lowers Gutted (eave×0.85)/Rubble/razed buildings (fly over ruins, rubble still crashes), obstacle LRU configurable (default 48); `StructureDamageResolver` (OBB shortest-distance falloff, closest part per building, deterministic heapsort, 0 B after `Prewarm`) via an optional `StoreSystem.StructureImpactHandler` (null = bit-identical; direct roof/wall hits detonate at contact, delayed fuzes honoured); guns untouched; bridges/dams skipped entirely until Phase 7 (orchestrator decision under 'bridges later'); examples: 500 lb vs house Rubble ≤ 7 m, Gutted 10–15 m, Light 20–25 m; church needs 3 direct hits; Cookie levels a block within 39 m; 985 unit tests. Wiring notes for Phase 3/6 are in the spec. Western Poland landmarks merged (Antigravity Gemini, ~83 min, one round): Wawel Castle + Cathedral, St Mary's + Cloth Hall (Kraków), Malbork Castle, Gdańsk Crane + St Mary's, Wrocław Town Hall + Cathedral (twin 98 m spires of 1912/1926), Poznań Old Town Hall — all intact mid-1944; `poland-west-1944` rebuilt on pop9 (10 landmarks, 38,316 cells, installed, backup `~/.cache/iron-skies/backup/poland-west-1944-structures.20261207-162321`); landmark starts regenerated. Destructible buildings Phase 1 merged (spec 0022 D1.1+D1.2, Antigravity Gemini, ~29 min; owner go 2026-12-07): engine-free `StructureIdentity` (canonical whole-building ids; verified on 22 real cells / 53,256 records + all 296 landmarks, 0 collisions), 1-byte `BuildingDamageFlags`, `game/assets/structures/destruction.json` (blast-only hardness; gun fields rejected), `WorldDestructionState` (1,024/cell cap, light-scratch eviction then 125 m razed-sector promotion, no repair, 65,536 soft cap, landmark map, 64-entry delta ring, integer-tick fire burn-down, order-independent state hash, session-only, 0-byte apply path after `Prewarm`), `IBuildingDamageReader` ready for D2.1; 27 new tests (964 total); nothing in the game uses it yet. Next: Phase 2 (D2.1 obstacle ids + ruin collision heights, D2.2 bomb/rocket blast resolver in `StoreSystem`) when the owner says go; open question for D2.2: skip bridges/dams entirely until Phase 7 (recommended). Airfield round 2 merged (Antigravity Gemini, ~62 min): alpha-scissor sagging camouflage netting with scrim and dappled shadows, battered coursed burlap sandbag walls with sod tops, gravel/earth dispersal pads under the pens (hide 25 m terrain facets), live wind-driven windsock (no allocation); full gates 10/10 after merging main (Main.cs auto-merged with the dialog lane); frame-time check was contended by the owner's interactive game session — counters show no real cost; showcase `10-airfield-alg-pen*.jpg`. Owner 2026-12-07: mountain ranges — stable LOD shape, then rocky surface (ROADMAP M5, order decided there). Greece landmarks merged (Antigravity Gemini, ~102 min, one round): Berliner Dom reworked to the post-24-May-1944 firebomb state (model only); Acropolis ensemble (walls, Parthenon in its 1944 Balanos-restored state, Erechtheion, Propylaia, Nike temple), Temple of Hephaestus, Panathenaic Stadium, Lycabettus St George chapel, White Tower of Thessaloniki; Corinth Canal is terrain (note only); `greece-1944` rebuilt on pop9 (9 landmarks, 31,306 cells, installed, backup `~/.cache/iron-skies/backup/greece-1944-structures.20261207-152951`); landmark starts regenerated; the Acropolis rock top and Agora read as bright featureless ortho. Merge helper for landmark lanes: `tools/orchestration/resolve_landmark_merge.py` (run mid-merge: unions the reference/spec docs and `precincts.tres`, rebuilds `assets-and-licensing.md` from main plus the lane's added/changed rows). UK landmarks merged (Antigravity Gemini, ~99 min, one round): Coventry Cathedral 1940 ruin with surviving spire, Forth Bridge (lattice cantilevers), Edinburgh Castle, Royal Liver Building, Liverpool Cathedral (1944 construction state: tower done, nave unbuilt), Durham Cathedral + Castle, York Minster; `england-wales-1944` (4 landmarks, 25,918 cells) and `scotland-north-england-1944` (4, 17,738 cells) rebuilt on pop9 and installed (backups `~/.cache/iron-skies/backup/*-structures.20261207-1516*`); landmark starts regenerated (297). Single-mission dialog merged (Antigravity Gemini, ~37 min; owner request 2026-12-07): aircraft + loadout pickers in the dialog from one `AircraftRegistry` (Settings uses the same source), two-level start picker (country → Airfield/Cities/Landmarks/Mountains) with cross-country search, `[Globe]` entries switch `--globe` on automatically, starts moved to data (`game/assets/starts/`, WGS84 lat/lon; all legacy ids resolve, capital round trip exact), landmark starts generated from every `theatres/*/landmarks.toml` by `tools/generate_landmark_starts.py` (289 landmarks at merge); 936 unit tests, full gates 10/10. **Rule: every landmark merge must run `python3 tools/generate_landmark_starts.py` (slow, ~3 min) and commit the JSON — `--check` and a unit test fail otherwise.** Follow-up: a connected HOTAS at idle can step the focused list via the default `ui_up` joypad axis. Airfield buildings merged (Antigravity Gemini, ~56 min): `Airfield.cs` primitives replaced by 19 original GLBs (656 KiB) placed per profile — Normandy ALG (Extra-Over Blister hangars, Nissen huts, bell/ridge tents, chequered flying-control caravan + signals square, Bedford fuel bowser, tractor, sandbagged blast pens with netting, windsock, dispersal hut, drum/ammo stacks, perimeter track), Class-A (T2 hangar, Type 12779/41 watch office), generic Luftwaffe (hangars, Flugleitung, Flak 38 pits, no insignia); visual only (no obstacles — deterministic gates byte-identical); +0.15 ms ground frame; 18 layout/seating tests (926 total); showcase `04-airfield-ground.jpg` + `10-airfield-alg-*.jpg`; follow-ups: camouflage net is a solid slab and sandbag walls read as dark blocks in the pen close-up, static windsock, facet shading under pens, multi-airfield placement still future work. Provence landmarks merged (Ollama DeepSeek, one round): Notre-Dame de la Garde, Pont Transbordeur (standing until 22 Aug 1944, manual rectangle), Palais des Papes, Pont Saint-Bénézet, Arènes de Nîmes, Pont du Gard, Arles amphitheatre + theatre; `provence-1944` rebuilt by the worker (7,355 cells, 8 landmarks, digest `ca6e2cb1…`, installed, backup `~/.cache/iron-skies/backup/provence-1944-structures.20261207-141314`); follow-ups: Fort Saint-Jean/Saint-Nicolas not authored, Garde/Palais stone grey-cream, Pont du Gard capture weak, Arles columns too thin. Central Italy landmarks merged (Antigravity Gemini, ~100 min + 33 min round 2): Monte Cassino 1944 ruin (round 1 read as an intact grey block — reworked into a jagged rubble field; model-only round so the pop9 bundle stayed valid), St Peter's + Bernini colonnade, Colosseum, Vittoriano (white marble calibrated), Castel Sant'Angelo + bridge, Pantheon, Castel Nuovo (Vesuvius is terrain); `italy-central-south-1944` rebuilt on pop9 (8 landmarks, digest `9ef31a48…`, installed, backup `~/.cache/iron-skies/backup/italy-central-south-1944-structures.20261207-132133`); tip: a model-only fix (same footprint/keys) never needs a bundle rebuild — start the rebuild early and iterate the GLB. Destructible-buildings research merged (Antigravity Gemini, ~14 min, docs only; owner request 2026-12-07): `docs/research/destructible-buildings/` (measured over all 44 bundles: 172 M records, cell p99 2,305 buildings; wire 2.1–2.8 B/building; 1,000 transitions/s ≈ 3.4 KB/s per nearby client) + spec draft (6 phases, sub-task table); orchestrator review: passed, prior-art row on IL-2/DCS/War Thunder unsourced; filed in ROADMAP M5; waiting for the owner's four answers before numbering the spec. Also found: 1 in 8 P9 procedural ids share the landmark key's top nibble — keep landmarks in a separate map. Spitfire round 9 sound merged (Antigravity Gemini, ~38 min): procedural soundscape (no recordings) — Hispano/Browning bursts at cited rates synced to round spawns, canopy-dependent airflow, buffet, gear hydraulic whine + lock thunks, pneumatic flaps, canopy slide, electric starter + booster-coil start sequence (lane's citation in `docs/audio/engine-sound.md`), hit clangs, glycol hiss, cockpit low-pass vs exterior with Doppler/pan/air absorption, `game/default_bus_layout.tres` (project-wide bus layout; existing engine synth bit-identical by fixed-seed hash); four OGG clips + spectrograms in `docs/media/showcase/audio/`, 0 clipped samples; 920 unit tests; the owner has to listen — the lane described them from spectra only; flaky `GearboxPower_DoesNotAllocate` failed again on the merge gate (3rd time today) and passed on rerun. North-west Russia landmarks merged (Ollama DeepSeek, 2 rounds): Peter and Paul Fortress + Cathedral, Admiralty (canvas-sheathed spire), St Isaac's (grey siege dome), Novgorod Kremlin (breach) + damaged St Sophia, Pskov Krom (authored wall and belfry replacing generic windowed blocks) + Trinity Cathedral, Oreshek ruin; fits .88–.99; `russia-northwest-1944` rebuilt by the worker (19,196 cells, 9 landmarks, digest `fb9c1221…`, installed); round-2 findings: the pale fortress interior and Oreshek shore band are the 120 m ortho, proven with a `--no-structures` capture (a useful review technique); the game samples the 30 m tile set at these sites, not GLO-90 (Pskov +6 m); follow-ups: Admiralty flat roofs/bare courtyard, Novgorod walls read low, St Isaac's porticoes coarse. German landmarks merged (Antigravity Gemini, ~88 min, one round): Berlin — Brandenburger Tor, Reichstag (burnt-out 1933 dome skeleton), Berliner Dom, Kaiser-Wilhelm-Gedächtniskirche (post-23-Nov-1943 ruin), Flakturm Zoo G- and L-tower (demolished 1947–48, manual footprints); Dresden — Frauenkirche (soot-darkened), Zwinger, Semperoper, Hofkirche (all intact until Feb 1945); no regime decorations; `germany-north-1944` (6 landmarks, digest `5cd5e8f7…`) and `germany-central-1944` (4, `56e5f65a…`) rebuilt on pop9 and installed (backups `~/.cache/iron-skies/backup/germany-*-structures.20261207-1*`); follow-up: Berliner Dom is the intact 1905 skyline but a firebomb on 24 May 1944 dropped the lantern into the nave — model the damaged state. Spitfire round 8 combat/flight effects merged (Antigravity Gemini, ~60 min): muzzle flashes at the C-wing Hispano/Browning positions, tracers following the existing rounds (render only), falling cases/links, hit decals at recorded hit points, glycol stream/oil smoke/fire from the existing damage model (no panel detachment — the damage model lacks it), wingtip vortices (g + humidity) and Schmidt–Appleman contrails, tyre spin, oleo compression from gear load, prop blade pitch from advance ratio; flight-model library gained read-only telemetry only (projectile slot/round index, a 16-entry hit-point ring buffer on `DamageTarget`, per-leg gear compression/load) — gates byte-identical; frame p50 +0.065 ms while firing; 913 unit tests; showcase `09-combat-fx-1..4.jpg`. Ukraine west landmarks merged (Antigravity Gemini, ~85 min, one round; relaunched once by the orchestrator to move the full build to pop9): Kyiv Lavra bell tower, Dormition Cathedral ruin (blown up 3 Nov 1941), Trinity Gate, St Sophia (13 domes) + bell tower, St Andrew's (`max_skirt`), Lviv Rynok town hall + 44 burgher houses, Latin Cathedral, St George's (`max_skirt`), Kamianets-Podilskyi castle (11 towers on the gorge), Khotyn fortress; buildings fit 0.89–0.99; St Michael's (demolished 1934–37) not modelled and its 1997–99 rebuild dropped by the new `[drop] osm_ways`; `ukraine-west-1944` (11 landmarks, digest `7899f184…`) and `poland-east-1944` (Brest Bayonet obelisk dropped, digest `1cc6428d…`) rebuilt on pop9 and installed (backups `~/.cache/iron-skies/backup/{ukraine-west,poland-east}-structures.20261207-10*`); pop9 cannot reach GitHub — push refs to it over SSH with `GIT_LFS_SKIP_PUSH=1` and check out with `GIT_LFS_SKIP_SMUDGE=1` (the structure build does not read GLBs); follow-ups: Khotyn has no Dniester in view (narrow GLO-90 river), Kamianets cliffs smoothed by GLO-90, generic courtyard wings bright beside St George's. Spitfire round 7 living exterior merged (Antigravity Gemini, ~52 min): read-only deflection telemetry drives ailerons/elevators/rudder on the real hinge lines, 85° split flaps, gear retraction sequence (LOD0/1/2), sliding hood on the ground (`--canopy`), radiator shutters; fixed Mk IX tail wheel kept; LOD0 59,650 tris; 9 pure tests (905 total); deterministic gates byte-identical; showcase `08-exterior-live-1..4.jpg`; flake seen once under load: `SuperchargerGearboxTests.GearboxPower_DoesNotAllocate` (tiered JIT); still open: trim tabs/door static, no tyre spin or oleo compression, rigid wings, prop pitch not visual. Spitfire round 6 living cockpit merged (Antigravity Gemini, ~57 min): control column pitch + spade-grip roll about the column-top hinge, rudder pedals, throttle/prop levers, trim wheels, UP/DOWN gear lamps, chassis selector, flap lever all follow live state; live aft mirror (192×64 SubViewport at 15 Hz); rpm vibration + g head offset (`--no-cockpit-life`, auto-off in fixed-camera capture/gate runs); 15 pure unit tests with 0-byte allocation checks (896 total); +465 tris, frame time +0.02 ms; showcase `07-cockpit-live-1..4.jpg`; still open: rigid hoses/boot, low-res flat mirror, cast windscreen arch, Perspex scratches, dial depth, minor switches static. Era rule `[drop] osm_ways`/`osm_relations` merged (Antigravity Gemini, ~20 min): opt-in drop by real OSM way/relation id (decoded from the libosmium area id: way ×2, relation ×2+1), runs before `[keep]` and `post_war_heritage`; absent key byte-identical (normandy digest `d262fa7c…` before = after); filled: Kyiv St Michael's 1997–99 rebuild (`ruthenian.toml`, ways 27830307, 514344711) and the 1971 Brest Bayonet obelisk (`polisheast.toml`, way 996636721 — owned by poland-east because the Geofabrik Poland outline crosses the Bug; move it to `ruthenian.toml` if a repin changes that); ukraine-west + poland-east rebuilt on pop9 after merge. Spitfire round 4–5 hero cockpit merged (Antigravity Gemini, ~1 h 7 min + 44 min): AP 1565J panel with raised blind-flying sub-panel and 2K dial/placard atlas, flat armoured windscreen + flat-section frames + hood rails + mirror, Mk II* reflector sight with the reticle collimated on the glass, port/starboard consoles, door + crowbar, Sutton harness, Spitfire-only canopy sky-bounce fill (no emissive), RAF interior grey-green calibrated against CC BY Fantasy of Flight photos (round 4 read saturated mint), slim walnut Bakelite bezels; 171,653 tris (was 262,655), 41 draws, 12.2 MiB GLB, frame time unchanged, 0 cockpit defects, take-off hash unchanged; showcase `05-cockpit-dawn.jpg` + new `05b-cockpit-noon.jpg`; review note: round 4 branched before visual polish, so its captures had the old dark clouds — always recapture after merging main; still not photoreal: cast windscreen arch, static mirror, no Perspex scratches, flat dial depth, procedural grime, controls not animated. Visual polish 1 merged (Antigravity Gemini, ~1.9 h, engine-wide): sea-horizon grey skirt removed at noon and low sun (sky holds the horizon colour to −3.4°; above ~11.5 km in low-sun `--globe` the ground colour may blend near the limb); backlit clouds get Henyey-Greenstein forward scattering + sky ambient (dawn clouds glow instead of dark smudges; midday unchanged, cloud ΔE 1.56); PSP per-plank detail fades with footprint/distance plus large-scale ALG wear lanes/bays (50 m waffle −88 %); top-down forest crown cover 17–23 % → 42–46 % (near spacing 17 m with distance thinning matched to mid, fuller crowns at zero extra tris, low-AGL `forest_pages` + under-canopy floor darkening; swamps stay open); frame p50 +0.096 ms worst (dense Ardennes), dawn sea −0.22 ms; showcase/README captures refreshed; 881 unit tests. Italy north landmarks merged (Antigravity Gemini, ~2.8 h, one round): Duomo di Milano (shrouded Madonnina), Galleria Vittorio Emanuele II (Aug 1943 bombed glass vaults), Castello Sforzesco (gutted Rocchetta), Mole Antonelliana (pre-1953 spire, 1906 star), Superga (`max_skirt`), St Mark's Basilica + Campanile + Doge's Palace (three entries), Arena di Verona, Bergamo Venetian walls (5.46 km circuit anchored on Porta San Giacomo, Smolensk single-gate pattern); IoU 0.866–0.978, all ≤ 20.6k tris; `italy-north-1944` rebuilt (28,827 cells, digest `61377907…`, installed, backup `~/.cache/iron-skies/backup/italy-north-structures.<ts>`); finding: `MountainPatchManager` lays `alps-1944` (50 m) over `europe-30m` in northern Italy (Bergamo −24.8 m) — landmark heights there must sample `alps-1944`, and `--globe` (`GeodeticTerrain` uses `europe-30m`) differs on steep slopes; follow-ups: Venice shoreline overrun submerges palazzi on Riva degli Schiavoni (terrain/water mask), Duomo/Arena stone bright at noon. Belarus landmarks merged (Qwen4, 3 rounds): Mir Castle (partially roofless), Nesvizh, Brest Fortress (Kholm Gate + barracks ring, 1944 ruin, placed by poland-east-1944), Grodno Fara; new opt-in `ground_fit = "max_skirt"` (grade at the highest ring sample + no-shadow earth skirt; absent key = byte-identical bundles); belarus + poland-east bundles rebuilt with landmarks and installed (0 issues, backup `~/.cache/iron-skies/backup/20261207-011731-belarus-r3`); merge note: a keep-both conflict resolution of `docs/assets-and-licensing.md` resurrected 46 pre-ADR-0015 CC BY rows — for that table take main's file and re-add only the lane's rows; follow-ups: the Brest capture shows the 1971 memorial "Bayonet" obelisk as a generic red tower (post-war; structures need an OSM-id/name exclusion for buildings like water's `exclude_names`), Brest's dark parade slab still reads large, skirt is a flat wall on steep relief. Spitfire LF Mk IX showcase merged `5670319` (Antigravity Gemini, one round; owner 2026-12-06: Spitfire is the showcase piece): exterior rebuilt from the CC0 MH434 mesh (span 11.2296 m, length 9.4656 m, side/top IoU .909/.938), 56,683 tris LOD0 14 MB, 4K albedo/normal + 2K ORM/AO, MK392 JE-J late May 1944 (no invasion stripes), cockpit refitted to the new canopy (0 defects, all live gauges kept), flight model untouched (Spitfire take-off 615 m / `ADDD460CA5345386`); the lane found that the "CC BY" Alexios cockpit reference is a War Thunder rip (`britain/spitfire-ix-early/cockpit/default/vehicle#…` node paths) — deleted from the tree, other 16 reference models scanned clean, still in private history (purge before going public, owner decision); follow-ups (round 2): paint too clean/sticker roundels, MK392 pointed rudder evidence, wheel wells, canopy glass, faceted cockpit grips, prop blur. Round 2 merged (agy, ~1 h 45 min): May 1944 weathering with integrated markings, rounded rudder kept after evidence check, wheel wells/oleo scissors/brake lines/tyres (LOD0 59,100 tris, 13.9 MB), Fresnel canopy + clear sight combiner, smoothed cockpit controls with per-part wear, Spitfire-only layered prop-blur disc (orchestrator fix: cached `StringName`s for per-frame shader params); round 3: pilot figure, canopy reflections, `--no-hud` hides the take-off prompt, exhaust shimmer/flame, README showcase frames. Eastern landmarks merged (Antigravity Gemini, one round): Odessa Opera, Potemkin Stairs + Richelieu, Vorontsov Palace (Lion Terrace), Swallow's Nest (unrestored post-1927 state), Smolensk kremlin wall stretches, Kursk Znamensky; ukraine-south + russia-west bundles rebuilt with landmarks and installed (0 issues); follow-ups: Swallow's Nest sits on flat 90 m terrain (no Aurora cliff), Vorontsov's Shuvalov wing still generic, Odessa cream stone slightly bright at noon. LOD from altitude merged (Antigravity Gemini, one round): runtime bug — `StructureStreamer.AddBakedMesh` painted every merged L2 block with one fixed palette row, ignoring the per-block dominant palette the bundles carry since `898891b` (Brussels orange slabs, ring ΔE 12.4); now uses `PaletteColour`; LOD fade uses vertically compressed distance (0.35·dy), view-aware roof shading; high-pose mean ring ΔE 5.30 → 1.89, low-level band ΔE 1.90, frame time +0.27 %; follow-ups: Brussels sparse-suburb ribbons (ring 2.8–3.0; build-side `BLOCK_BUFFER_M`/relief split proposal), bomber altitude 8–12 km and `--globe` not profiled; un-rebuilt bundles show the house palette until the L2 rebuild reaches them. Aircraft photoreal data research merged (Antigravity Gemini, one round, docs only): `docs/research/aircraft-photoreal/` — 26 dossiers + completeness matrix (top: P-51D-25 and C-47A 17/18; A-20G, Lancaster, B-17G, B-24J, B-26B, P-38J 16; bottom: Bf 109 K-4 5/18, Ju 88 A-4 9, Typhoon/Spitfire XIV/Fw 190 D-9 10); 75 Sketchfab candidates marked "needs account" for the owner; **no aircraft rebuild until the owner approves a type's data**; reference models in `art/reference-models/` (7, cleaned). R33 south-west France merged (local DeepSeek; `france-southwest-1944` 31,030 cells, 7.43 M records, 212.8 MiB, built with the final L2 palette code; water `water-france-southwest-1944` 2,331 tiles, Loire seam; registry 43 regions 0 dup; flat + globe; Oradour kept as the 1944 ruin, post-war new village dropped; follow-ups: landmarks — Bordeaux U-boat base (generic hall today), Saint-André, Saint-Sernin, Capitole, Carcassonne Cité, Albi, Oradour church; registry re-check when R34 (east of 3.0° E, built in parallel) merges). Forests east merged `098a876` (Antigravity Gemini 4 Neon, 2 rounds — first tier-G lane: careful, measured, honest): forests for all 43 regions (`forests-all43`: 20,687 tiles, 8.72 M polygons, 2.09 GB, digest `d94ddce0…`, installed locally), optional east canopy page beyond +2,000 km (globe only), optional 0.5° `rgb3600` geodetic detail ortho tier (Odessa prototype installed; full east ~1 GB/2.7 h — plan in spec 0021), canopy now area-averaged (old binary drawing inflated coverage 5–17×, e.g. Caen 10×, Kyiv 5.5×) and the coarse canopy vertex lift starts at 24 km (it had buried L1/L2 buildings and globe water — flat theatre far-forest look changes too), hashed mid-billboard thinning (no diagonal striping); follow-ups: OSM `wetland=swamp` as forest (owner 2026-12-06), near-tree crossed-plane look and near/mid tree mismatch (spec 0017 items 7–8), the export presets do not list structures/forests bundles (the owner's desktop build of 2026-11-28 predates them). R32 western Russia merged (local DeepSeek; `russia-west-1944` rebuilt by the orchestrator after merging main with the L2 palette code: 41,299 cells, 2.10 M records, 63.4 MiB, 410 border cells fewer than the worker's build because `ukraine-east-1944` (R30, earlier in the registry) now owns the Geofabrik extract overlap; water `water-russia-west-1944` 5,322 tiles; registry 40 regions, 0 dup; globe only; follow-ups: forests/canopy and detail ortho east (agy-forests lane), landmarks — Smolensk kremlin walls, Kursk Znamensky, Voronezh, Prokhorovka field). R31 north-west Russia merged (local DeepSeek; russia-northwest-1944 19,196 cells + russia-svir-1944 1,535 cells, water 4,889 tiles; 0 dup over 39 regions; globe only; follow-ups: 542 m Velikaya/Lake Pskov water seam against water-baltics-1944 (R20a rebuild or a pack-priority rule), Velikiye Luki fortress is an OSM node only (landmark), landmarks — Peter and Paul, Admiralty, Novgorod/Pskov kremlins, Oreshek). Finland landmarks merged `afbc07b` (Qwen4, one round: Helsinki Cathedral, Uspenski, Turku Castle 1944 shell, Olavinlinna; bundle swapped, backup `~/.cache/iron-skies/backup/20261206-093644`; follow-ups: Olavinlinna stands in open water — `water-finland-south-1944` lacks the castle island; Uspenski brick reads pink; Unsloth Studio unloaded the Qwen4 model at the end of the session (no final report) — the owner must reload it before the next Qwen lane; second `*_DoesNotAllocate` flake today (`TakeoffPilotTests.Compute_DoesNotAllocate`, 8,104 B under gate load)). Hungary/Slovakia landmarks merged `dcf06b9` (Qwen4, one round: Matthias Church + Bastion, Esztergom, Bratislava 1944 ruin, Bojnice; bundle swapped, backup `~/.cache/iron-skies/backup/20261206-060850`; follow-up: `GearboxPower_DoesNotAllocate` flaked once in the full suite — 6,296 B — passes alone 3/3). R20b Belarus + western/central Ukraine merged (Ollama DeepSeek, finished on local DeepSeek; 37,289 + 66,473 cells, water 12,426 tiles, Dnieper cascade reservoirs dropped; 0 dup; globe only; follow-ups: landmarks — Lviv Rynok, Kyiv Lavra/St Sophia, Brest Fortress, Mir/Nesvizh, Kamianets-Podilskyi; 1944 Dnieper bed; Dniester gap in Moldova). R29 southern Finland + Karelian Isthmus merged `d04cd47` (Ollama DeepSeek, finished on local DeepSeek after the 2026-12-06 Ollama limit; 22,338 + Karelia cells, water 3,872 tiles; 0 dup; globe only; follow-ups: landmarks — Helsinki Cathedral, Suomenlinna, Turku Castle, Viipuri, Olavinlinna). R28 southern Balkans merged (Ollama DeepSeek; 50 border duplicates with R25 from the parallel build → orchestrator ownership rebuild, 0 dup; globe only; follow-ups: P9 fill for Sofia/Plovdiv/Niš estate gaps, clip 2,037 water tiles overlapping R17). R27 Switzerland merged (Ollama DeepSeek; 9,090 cells, registry 32 regions 0 dup; follow-up: Lake Lugano 25.7 m seam needs R13 water rebuild with the Swiss extract). Polish landmarks merged (Qwen4, accepted in 1 round — lessons from the Czech batch held). P9 fill merged (Sol, 2 rounds; Athens empty grid cause = era filter dropping housing under modern commercial zoning, now opt-in restored; 64,829 fill houses in 28 Greek cells, filled Greece bundle installed; open: coverage 40 % vs 59 % in kept blocks, Piraeus patchy, sparse mode needs per-region thresholds). R25 Yugoslavia NW merged (Ollama DeepSeek; registry 31 regions 0 dup despite parallel build with R24; follow-ups: minaret archetype, Borongaj/Maribor works unnamed). P9 round 1 not merged (fill too thin, Athens wide frame unchanged) — round 2 running. R26 Greece & Crete merged (Ollama DeepSeek; 31,306 cells, globe only, registry 30 regions 0 dup; Athens polykatoikia drop leaves empty street grids → P9 lane). Water fix: flat theatre skips globe-only tiles (R17 pack had errored on every flat launch). R24 Hungary & Slovakia merged (Ollama DeepSeek; 31,453 cells after the orchestrator's ownership rebuild — first build had 50 border duplicates with R23 because both ran in parallel; lesson: region lanes built in parallel must be re-checked against main's registry and rebuilt if they border). R20a Baltic states merged (Ollama DeepSeek; 44,399 cells, globe only, registry 28 regions 0 dup; duplicate geodetic water helper dropped in favour of R17's `dem_source`; 56 % of land lacks flat 30 m tiles → 90 m fallback). R17 Romania merged (Ollama DeepSeek; 30,771 cells, globe only, geodetic height source + opt-in lat/lon ownership clip; registry 27 regions 0 dup; follow-ups: refinery tank/column archetype, 1944 Iron Gates gorge + imagery shows modern lake). Czech castles merged (Qwen4, 2 rounds: Kokořín/Bouzov round 1; Pernštejn and Krumlov reworked after real-scale review — Qwen relapses to flat slabs on complex sites and under-uses budgets; keep per-round review). Globe gunner gap merged (MAI, 39 credits): chaos, not a bug — tick-0 slot offsets of 8–13 mm, flat-physics globe gives 250 hits, flat ±1 cm gives 216; new `--globe --gunner-globe-gate` first-pass check 15/15. Globe phase 5 merged (Sol, 277 credits; ECEF multiplayer with versioned snapshots, mixed flat/globe refused, 2.25 vs 2.13 kB/s per client, server pages ≤ 46 MiB/peer, replays byte-identical; globe net smoke incl. combat passes; open: Windows parity, multi-area server capacity). R23 Poland east merged (Ollama DeepSeek; 42,659 cells, water 154 MiB, registry 26 regions 0 dup; Warsaw Ghetto site empty, post-war Warsaw/Nowa Huta dropped; follow-ups: Masuria brick palette, lake fan artefact, Mielec ortho). Globe combat merged (Sol, 240 credits; hunt/intercept/strike/dive/mission match flat, 410 km strike hit, replay identical; OPEN: gunner full encounter 91 globe vs 224 flat hits — first pass 15/15; investigating). Globe phase 3 merged (Sol, 309 credits; integer-degree WGS84 pages, 1,792 pages/level, old east edge gap 0.183 mm; 3.4 GB `europe-geodetic-1944` installed in main (git-ignored); proof flights Bucharest/Ploiești/Crete/Kursk; eastern regions keep extended zone-30 authoring; R17/R20 now unblocked on `--globe`; open: quiet perf sign-off, Crete coast stair-steps). Globe take-off gap merged (MAI, 35 credits): no bug — globe 611.3 vs flat 615 = exact curved contact −7.1 m (flat ±0.5 m normal approximation), gravity +1.6, Coriolis +0.5, distance definition +1.0; follow-up: flat ground-normal approximation costs ~1 % take-off distance. Globe phase 4 merged (Sol, 299 credits; geodetic spawns, WGS84 geodesics, formations on globe within 0.5 m of flat, Normandy→Milan B-17s within 420 m, true-north HUD; OPEN: hunt/intercept/strike/gunner disabled on globe — combat objects need a frame-aware world). Globe render perf merged (Sol, 319 credits; Milan globe p95 3.8–4.9 ms vs flat 21.6–25.7 ms — globe now skips redundant terrain remeshes that the flat path still does (follow-up: port to flat, render-only); far mesh 1.43–2.16× flat; quiet-machine sign-off still open). Globe phase 2 merged (Sol, 205 credits; 4 runway fixtures pass, geoid ≤ 4 mm vs PROJ, 1.2 MB EGM2008 crop, replay hash identical ×2 over 19,749 ticks; globe goldens Spitfire 611.307 m/5123, C-47 695.151, P-38J 1156.321; OPEN before globe default: explain globe Spitfire 611.3 m vs flat 615 m (stronger g should lengthen the run), Windows parity run). Globe phase 1 merged (Sol, 365 credits; terrain LOD seams ≤ 0.17 mm, water ≤ 2 mm, horizon band fixed; open: far prewarm 19.5–21.2 ms vs 5.4–6.4 flat (target 2×), Milan p95 +3.5 ms). R15 Denmark & S Norway merged (Ollama DeepSeek; 30,447 cells, registry 25 regions 0 dup; water pack 338 MiB from 478k lakes; worker ran bare godot tests — only logs written to owner dir; rule added). Spec 0012 finish merged (Sol, 369 credits; Dryden, fuel CoG/inertia for 5 fighters, data pass; 11 take-off goldens moved 1–16 m with documented causes — Spitfire default now 615 m / tick 5141 / `ADDD460CA5345386`; gunner gate now rounds=11548 hits=224). Globe phase 2 unblocked. Owner 2026-12-05: globe ASAP; no external 0012 agent — 0012 and globe sequenced by me (0012 flight model ∥ globe p1 render; globe p2 gravity after 0012). R18 Mediterranean islands merged (Ollama DeepSeek; 15,192 cells, registry 24 regions 0 dup ids; packs installed; follow-up: western Sicily 30 m tile 49,13 missing). Globe prototype merged (Sol, 265 credits; opt-in `--globe`; Sol's verdict: go with changed approach — per-unit similarity only for discrete objects/2 km cells, continuous surfaces reprojected per vertex, ellipsoid-normal gravity; phases 1–5 ≈ 19–37 dev-days in spec 0021; adds `AircraftSimulator.ReframePose` — tell the 0012 agent). R12 Italy central & south merged (local DeepSeek; 16,634 cells, water 1,093 tiles, packs installed; review shots retaken by orchestrator — worker omitted `--autopilot --bandits 0`). R17 Romania blocked: Bucharest/Ploiești lie ~2,100 km east of the theatre origin, beyond the ±2,000 km terrain extent — needs a terrain extension first. Max two concurrent `build_structures` (three region lanes). Hluboká castle merged (Qwen4 L2 trial, 3 rounds: r2 IoU .891 table-top → r3 .907 wings/court/skyline after specific feedback; verdict: L2 fit for smaller landmarks with an orchestrator real-scale render review per round; roof mitres on curves remain). Engine exhaust roar merged (Sol, 131 credits; wideband distance better on all 5 pistons, Merlin .759→.466; `--engine-roar-off` A/B). R13 Italy north merged `f482c14` (local DeepSeek; 28,827 cells, water 2,038 tiles, packs installed; follow-ups: landmarks Duomo/Mole/St Mark's/Arena, Venice shoreline overrun). Engine sound synthesis merged `cafe7b2` (Sol, 304 credits; 26 types; tones match recordings, broadband roar under-represented — owner listening pending). P-38J + Mosquito hero cockpits merged (Sol, 724 credits, gate 0 defects) — **all 13 tier-A types now have hero cockpits; column 7 waits for the owner's look**. Me 262 hero cockpit merged `652d17b` (Sol, 20 min, gate 0 defects; column 7 waits for the owner). Isolated tool profiles + `tools/new_worktree.sh` merged `4e73877` (Qwen4; note: `--local-region` refuses symlinked generated sets — convert by hand as before). All-axis trim merged `a5d41e2` (MAI, spec 0019, 26 cited fits; run_gates 10/10). `tools/run_gates.sh` merged `8b9e302` (Qwen4) — **use it for every merge** (first run on main: 10/10 PASS). Czech landmarks merged (Sol, 14 landmarks, Czech bundle rebuilt and installed). All-aircraft take-off goldens merged `0cdd838` (Qwen4; `tools/check_takeoffs.py`, 27/27 OK). Take-off source research merged (Qwen4; no matched primary runs for XIV/Mosquito/A-20G/P-38J — Mosquito card quote verified). Qwen4 chores merged `3522a67` (current goldens in docs; cockpit GLBs −7.2 %, geometry hashes identical). R14 Provence merged `a83b22e` (local DeepSeek, ~2 h; bundle + water pack installed locally; follow-ups: 30 m terrain gap 18.5 %, Drôme strip, landmarks). Grey-ground fix merged `cf0838b` (Sol; cause: missing near chunks during re-LOD, not water; five 30 m London tiles reinstalled locally, runtime-capped at 60 m). CLI start-location fix merged `071f72c` (Qwen4, first lane — clean, tested, honest). LOD transitions merged `ba63e23` (Sol, 4 rounds; frame time +6.6 % worst vs +5 % budget accepted; five 30 m London ortho tiles installed locally, backups kept). P-38J merged `d9ab612` (round 3 on the **local** DeepSeek V4.1 Flash: PD P-38L GA cleaned, IoU 0.972/0.935 — first art lane on the cluster model, worked). **CI was red from 2026-12-04 ~14:00 to 2026-12-05 04:50** (net smoke required the git-ignored OSM pack; fixed `ca6f7f0`) — after every push run `gh run watch` on the new run; `run_gates.sh` passes locally with content packs CI does not have. Pause menu + Back-everywhere merged `cf1f3f0` (MAI, 2 rounds; round 1 hung headless tests and held the GPU lock — lock rule tightened). `--autopilot` for captures merged `d996052`. **All ten 3D cockpits pass the geometry gate** (Spitfire IX/XIV `e367cd5`, MAI 109 credits; column 7 ticks wait for the owner's look). Rivers round 3 merged `5c0851d` (Sol, 372 credits; packs england-southeast, loire, normandy reinstalled locally, backups kept). Typhoon/Tempest cockpits fixed `edef562` (MAI, 160 credits). Roster follow-ups merged `cbe1a19` (Me 262 track + lift-off, XIV Griffon ratings; XIV and Mosquito column 5 still need matched take-off sources). P-51D/P-47D cockpits fixed `ea70c9a` (MAI 2 rounds + orchestrator material fix). Mosquito merged `337e231` (Sol, 485 credits; columns 1–4, 6, 8). Forests from altitude merged `79daceb` (Sol, 365 credits; crisp OSM edges + crown relief, no bundle rebuild). Fw 190 A-8/D-9 cockpits fixed `a3c09a9` (MAI, 133 credits; D-9 gauges were translated twice). Rivers round 2 merged `8e68404` (Sol, 690 credits; `water-low-countries-1944` reinstalled locally; open: Loire haze at 40 km, sharp engineered banks, blocky docks). Me 262 merged `019a754` (DeepSeek, 2 rounds; gear-track gap follow-up). Rivers round 1 merged `fac85ad` (Sol, 289 credits; rebuilt Meuse pack `water-champagne-lorraine-1944` installed locally, backup kept). Render-stall monitors merged `9686e19` (pipeline compilation ruled out; residual 33 ms frames GPU-bound during initial streaming — needs GPU timestamp profiling, open). Bf 109 G-6/K-4 cockpits fixed `8962968` (MAI, 2 rounds, 289 credits). Formation performance merged `6715041` (ERNIE, 2 rounds). Landmarks batch 5 merged `8ba2331` (Sol, 302 credits; installed). Landmark visibility merged `d26dfc1` (Sol, 2 rounds, 692 credits; far silhouettes, precincts incl. obstacle field). Cockpit geometry gate merged `a8b4a04` (MAI, 2 rounds, 391 credits; 2–20 ranked defects per cockpit). Landmarks batch 4 merged `8fbe7e1` (Sol, one pass, 342 credits; bundles installed). Stream-stall merged `f48fefb` (budget + trace + off-thread water; >30 ms frames 16 → 7; 2 orchestrator fixes). Ar 234 merged `53699a1` (DeepSeek, one pass, full gate). Landmarks batch 3 merged `15a3ca6` (Sol, 2 rounds, 625 credits; bundles of 5 regions installed locally, backups in `~/.cache/iron-skies/backup/`); follow-up: generic buildings/trees partly obscure landmarks (needs normal region rebuilds).

**Owner requests, 2026-12-03 (on the list; order of the queue above unchanged):**
- **Reboots and pop9 builds (2026-12-07)** — a pop9 build launched through a held-open SSH session dies when this PC reboots or the session drops. Launch pop9 builds detached (`nohup … > ~/build-<r>.log 2>&1 &` on pop9) and poll. Current reboot snapshot and resume steps: [`orchestration-handover.md`](orchestration-handover.md).
- **Local DeepSeek lanes can stall silently (2026-12-07)** — R34 sat 22 h on "waiting for 4 background jobs" with no build running and an unchanged log. Check a local-model lane's log mtime when its waiter has run for hours; if it has not moved for > 1 h and nothing it started is running, stop it and hand the lane to Antigravity with a handover brief (merge main into the branch first). Owner 2026-12-07: agy quota is plentiful, prefer it over the slow local model.
- **Worktree region dirs are symlinks into main (2026-12-07)** — `game/assets/terrain/<region>` in a worktree is usually a symlink to the main checkout's directory; `ls -la <region>/` follows it and shows a plain `structures` dir. Before deleting or replacing a bundle in a worktree run `readlink -f` on the region dir and the bundle dir; to make a local copy, `rm` the **symlink** (`test -L`), `mkdir`, then `cp -a`. Incident: the orchestrator ran `rm -rf structures` inside a symlinked `ukraine-west-1944` and deleted main's installed bundle; restored the same day from pop9's copy of the L2 build (pop9 keeps the last bundle it built for each region it drove — check there first); registry 0 dup.
- **Licences: open code, protected assets (ADR-0015, 2026-12-06)** — briefs for art lanes say the output is a protected asset (`LICENSE-ASSETS.md`), never CC BY; inbound rule unchanged (CC0/CC BY/PD/MIT-style only; no SA/GPL/NC/ND). Licence labels on model sites are claims: before using a third-party model, scan node/mesh/material names for ripped-game markers (War Thunder `vehicle#`, `…/cockpit/default/`, IL-2/DCS paths) and check the origin (FlightGear GPL, SketchUp warehouse) — the Alexios "CC BY" Spitfire cockpit was a War Thunder rip.
- **Aircraft rebuilds need the owner's go-ahead (2026-12-06)** — research/data collection lanes are fine; never start modelling, rebuilding or re-texturing an aircraft until the owner approves that type's data.
- **Game icon, README redo, photoreal exterior aircraft (owner, 2026-12-06)** — `docs/ROADMAP.md` M5: no game icon yet; README and all its images are obsolete (redo with current-build shots, no exterior aircraft close-ups yet); exterior aircraft are malformed/cartoonish (best: Spitfire, B-24, Bf 109 G) → blueprint re-audit then photoreal texture pass.
- **Trees up close (owner, 2026-12-06)** — near trees read as X-shaped crossed planes, and near vs mid tree LODs look very different (visible handover); spec 0017 remaining work items 7–8.
- **Vegetation / forests** — spec 0017 merged `70eb3c3` (low level strong; 3,000 m canopy soft; packs/upload need the owner); real forests over the whole theatre (OSM `landuse=forest`/`natural=wood` plus a
  land-cover fallback), GPU-instanced trees with near meshes, mid billboards and a far canopy layer on the terrain
  (today `OsmDetail.cs` scatters ≤ 1,500 trees per tile near the camera only). New spec.
- **Water surfaces and rivers** — geometry for all 20 regions merged `28d28b4`; shading ("looks like water") lane above; regions outside the 20 still legacy.
- **Photorealistic cockpits** — spec 0016 rounds 1–2 merged `56a8396` (3D Spitfire IX, 246k tris, live gauges); owner: "the Spitfire cockpit looks good" — accepted as the bar; texture-led pass 3 deferred; fighter cockpits + fix round merged (`9ff8558`, `1caafc8`); owner: canopy frames and part placement still poor — no more Sol cockpit rounds until a geometric gate or human-made assets (owner asked to research Printables models: blocked by HTTP 403 and the licence rule, awaiting owner decision); the current cockpits are generic. Per-type cockpits from manuals and reference
  photos (instrument layout, PBR wear, readable gauges driven by the sim), hero types first (Spitfire IX,
  Bf 109 G-6, P-51D, Fw 190 A-8), Sol for the art. New spec.
- **View range grows with altitude** — spec 0015 merged `c99d31a` (100 km low, 150 km at 6,000 m; follow-ups: weather fog hook, 200 km clear band); today the near terrain chunks end at 10 km (`TerrainWorld.NearRadiusMeters`)
  and the owner sees mountains only ~10 km away; wanted: 80–100 km distant mountains, simplified, at altitude
  (far terrain rings/clipmap from the 90/250/500 m sets, altitude-dependent radius and fog, horizon
  silhouettes). New spec.

Leftover worktrees safe to remove (merged): `iron-skies-wt/0013-formation-ai`,
`iron-skies-wt/fm-realism` (the owner's earlier sessions).
